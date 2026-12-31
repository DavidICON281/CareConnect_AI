"""CareConnect web app: a welcoming home page, log in and sign up, a daily dashboard, voice chat and personal details."""

import asyncio
import base64
import os
import hashlib
import json
import threading
from datetime import datetime, time, timedelta
from html import escape
from pathlib import Path

import streamlit as st

from backend.services.call_service import calls_are_enabled, to_international
from backend.services.telegram_service import telegram_is_enabled
from backend.services.real_alerts import real_alerts_allowed
import streamlit.components.v1 as components
from audio_recorder_streamlit import audio_recorder
from sqlalchemy import select

from backend.database import models  # noqa: F401  registers the tables with Base
from backend.database.connection import Base, SessionLocal, engine
from backend.database.models import User
from backend.database.family_models import InviteCode
from backend.database.family_queries import (
    create_invite_code,
    get_family_members,
    get_people_i_help,
    is_family_account,
    mark_dose_taken,
    recent_dose_history,
    redeem_invite_code,
    todays_doses,
)
from backend.database.queries import (
    add_appointment,
    add_contact,
    add_medication,
    add_shopping_item,
    delete_appointment,
    delete_contact,
    get_appointments,
    get_contacts,
    get_medications,
    get_or_create_preferences,
    get_shopping_items,
    log_call,
    remove_shopping_item,
    stop_medication,
    update_contact,
    update_preferences,
)
from backend.memory.session import CareContext
from backend.orchestrator import run_care_agent
from backend.safety.permissions import hash_password, verify_password
from backend.safety.validation import normalise_time, normalise_uk_phone
from backend.services.notification_service import (
    get_new_notifications,
    get_open_emergency,
    mark_delivered,
    resolve_emergencies,
)
from backend.services.personal_reminders import todays_reminders
from backend.services.letter_service import explain_letter
from backend.services.voice_service import speech_to_text, text_to_speech

Base.metadata.create_all(engine)


@st.cache_resource
def ensure_demo_data() -> None:
    """Add the demo accounts the first time the app starts with an empty database (for example when hosted)."""
    from sqlalchemy import func, select

    from backend.database.connection import SessionLocal
    from backend.database.models import User
    from backend.database.seed import seed_demo_data

    with SessionLocal() as session:
        empty = session.scalar(select(func.count()).select_from(User)) == 0
    if empty:
        seed_demo_data()

    # Keep the demo account's password in step with the private setting, if one is set.
    private_password = os.getenv("MARGARET_PASSWORD", "")
    if private_password:
        from backend.safety.permissions import hash_password, verify_password

        with SessionLocal() as session:
            margaret = session.scalar(select(User).where(User.email == "margaret@demo.careconnect"))
            if margaret is not None and not verify_password(private_password, margaret.password_hash):
                margaret.password_hash = hash_password(private_password)
                session.commit()


ensure_demo_data()

STYLES = Path(__file__).parent / "styles.css"
SIMPLE_STYLES = Path(__file__).parent / "simple.css"
HELP_MESSAGE = "This is an emergency, I need help"
live_microphone = components.declare_component(
    "live_microphone", path=str(Path(__file__).parent / "components" / "live_mic")
)
MIN_AUDIO_BYTES = 8000  # shorter recordings are empty or a mis-tap, so they are ignored


def photo(photo_id: str, width: int = 1200) -> str:
    """Return the address of a free Unsplash photo, sized for the page."""
    return f"https://images.unsplash.com/{photo_id}?auto=format&fit=crop&w={width}&q=80"


# Our own photos, saved in the static folder
HERO_PHOTO = "app/static/couple-laptop.jpg"
EVERYDAY_PHOTO = "app/static/woman-phone.jpg"
FAMILY_PHOTO = "app/static/couple-waving.jpg"

# Free Unsplash photos for the other places
SOFA_PHOTO = photo("photo-1758691031402-5cfbeebc6162", 1800)
SELFIE_PHOTO = photo("photo-1758612897396-6a017bb89f37", 1800)
LOGIN_PHOTO = photo("photo-1758686253896-e6c76b6f7aa1", 1200)
SIGNUP_PHOTO = photo("photo-1791413627863-76c22bab5294", 1200)

logged_in = "user_id" in st.session_state
st.set_page_config(
    page_title="CareConnect",
    page_icon="💙",
    layout="wide",
    initial_sidebar_state="collapsed",
)
st.markdown(f"<style>{STYLES.read_text()}{SIMPLE_STYLES.read_text()}</style>", unsafe_allow_html=True)


# ---------- Small helpers ----------

def html(content: str) -> None:
    """Show a piece of our own HTML on the page."""
    st.markdown(content, unsafe_allow_html=True)


def greeting(now: datetime) -> str:
    """Return a greeting that fits the time of day."""
    if now.hour < 12:
        return "Good morning"
    if now.hour < 18:
        return "Good afternoon"
    return "Good evening"


def clean(check, value: str) -> str | None:
    """Run a phone or time check and return None instead of an error for bad input."""
    try:
        return check(value)
    except ValueError:
        return None


# ---------- Accounts ----------

def log_in(email: str, password: str) -> User | None:
    """Return the user if the email and password are correct, otherwise None."""
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is not None and verify_password(password, user.password_hash):
        return user
    return None


def register(name: str, email: str, password: str, invite_code: str = "") -> str | None:
    """Create an account, and link it to the person who made the invite code if one is given.

    Return an error message, or None if it worked.
    """
    email = email.strip().lower()
    if len(password) < 8:
        return "Please choose a password with at least 8 characters."
    with SessionLocal() as session:
        if session.scalar(select(User).where(User.email == email)) is not None:
            return "An account with this email already exists."
        if invite_code.strip():
            invite = session.scalar(select(InviteCode).where(InviteCode.code == invite_code.strip().upper()))
            if invite is None or invite.used_at is not None or invite.expires_at < datetime.now():
                return "That invite code is not valid. Please ask for a new one."
        user = User(
            name=name.strip(),
            preferred_name=name.strip().split()[0],
            email=email,
            password_hash=hash_password(password),
        )
        session.add(user)
        session.commit()
        if invite_code.strip():
            return redeem_invite_code(session, user.id, invite_code)
    return None


def start_session(user: User) -> None:
    """Remember who is logged in for this browser."""
    st.session_state.user_id = user.id
    st.session_state.user_name = user.preferred_name or user.name
    st.session_state.chat = []
    st.session_state.reminders = []
    with SessionLocal() as session:
        st.session_state.is_family = is_family_account(session, user.id)
    st.query_params.clear()


# ---------- Public pages: home, log in, sign up ----------

NAVIGATION = (
    '<div class="cc-announce">CareConnect is a student portfolio project with demo data. '
    "In an emergency, always call 999.</div>"
    '<div class="cc-topnav"><div class="cc-wrap">'
    '<a class="cc-brandmark" href="?" target="_self"><span class="cc-badge-logo">♥</span>'
    '<span class="cc-brandname">CareConnect</span></a>'
    '<div class="cc-links"><a href="#features">Features</a><a href="#families">For families</a>'
    '<a href="#how">How it works</a><a href="#help">Help</a></div>'
    '<div class="cc-navright"><a class="cc-login-link" href="?view=login" target="_self">Log in</a>'
    '<a class="cc-btn" href="?view=signup" target="_self">Create account</a></div></div></div>'
)

SLIDES = [
    (HERO_PHOTO, "An older couple using a laptop together", "Your friendly voice assistant",
     "Care that feels <em>like family.</em>",
     "Gentle reminders for tablets and appointments, family one tap away, and help straight away when it matters."),
    (SOFA_PHOTO, "A smiling older couple at home", "Spoken reminders",
     "Never miss a tablet <em>again.</em>",
     "CareConnect reminds you out loud at the right time, and checks in gently if you forget."),
    (SELFIE_PHOTO, "A grandfather and grandson taking a selfie", "Family close by",
     "Stay close to the people <em>you love.</em>",
     "Just say “call my daughter”. In an emergency, your family is alerted at once."),
]


def slideshow() -> str:
    """Return the HTML for the photo slideshow at the top of the home page."""
    slides = ""
    for image, alt, tag, title, text in SLIDES:
        slides += (
            f'<div class="cc-slide"><img src="{image}" alt="{alt}"><div class="cc-wrap">'
            f'<span class="cc-tag">{tag}</span><div class="cc-big">{title}</div><p>{text}</p>'
            '<div class="cc-actions"><a class="cc-btn" href="?view=signup" target="_self">Get started, it\'s free</a>'
            '<a class="cc-btn-ghost" href="?view=login" target="_self">I have an account</a></div></div></div>'
        )
    return f'<div class="cc-slides">{slides}<div class="cc-dots"><span></span><span></span><span></span></div></div>'


def photo_row(image: str, alt: str, mini_icon: str, mini_title: str, mini_text: str,
              kicker: str, title: str, text: str, checks: list[str], button: str, flip: bool = False) -> str:
    """Return the HTML for one section with a framed photo on one side and text on the other."""
    items = "".join(f"<li>{check}</li>" for check in checks)
    return (
        f'<div class="cc-row{" cc-flip" if flip else ""}"><div class="cc-frame"><img src="{image}" alt="{alt}">'
        f'<div class="cc-mini"><i>{mini_icon}</i><div><b>{mini_title}</b><span>{mini_text}</span></div></div></div>'
        f'<div><div class="cc-kicker">{kicker}</div><div class="cc-title2">{title}</div>'
        f'<div class="cc-text">{text}</div><ul class="cc-checks">{items}</ul>{button}</div></div>'
    )


def box(icon: str, colour: str, title: str, text: str) -> str:
    """Return the HTML for one feature card."""
    return f'<div class="cc-box"><div class="cc-icon" style="background:{colour}">{icon}</div><b>{title}</b><span>{text}</span></div>'


def step(number: int, title: str, text: str) -> str:
    """Return the HTML for one numbered step."""
    return f'<div class="cc-box"><div class="cc-num">{number}</div><b>{title}</b><span>{text}</span></div>'


def question(title: str, answer: str) -> str:
    """Return the HTML for one question that opens when tapped."""
    return f"<details><summary>{title}</summary><p>{answer}</p></details>"


def show_home_page() -> None:
    """Show the public home page, laid out like a modern website."""
    join = '<a class="cc-btn" href="?view=signup" target="_self">Create a free account</a>'
    html(
        '<div class="cc-site">' + NAVIGATION + slideshow()
        + '<div class="cc-wrap"><div class="cc-stats">'
        '<div class="cc-stat"><b>Free</b><span>To use, no card needed</span></div>'
        '<div class="cc-stat"><b>60 sec</b><span>To create an account</span></div>'
        '<div class="cc-stat"><b>24/7</b><span>Reminders on time</span></div>'
        '<div class="cc-stat"><b>1 tap</b><span>To call your family</span></div></div>'
        + photo_row(
            EVERYDAY_PHOTO, "An older woman smiling at her phone", "✓", "Tablet taken", "Confirmed at 08:02",
            'Made for <em>everyday life</em>', "Help for the little things, every single day.",
            "Tablets, appointments, the shopping list and calls to family. Just ask in your own words "
            "and CareConnect answers out loud.",
            ["Spoken reminders at the times you choose", "A gentle check if a tablet is missed",
             "Shopping list and appointments in one place"],
            join,
        )
        + photo_row(
            FAMILY_PHOTO, "An older couple waving on a video call", "📞", "Calling Susan…", "Your daughter",
            'For <em>families</em>', "Peace of mind, without taking over.",
            "Help set everything up from anywhere. If a tablet is missed you get a calm text, "
            "and in an emergency you are alerted first.",
            ["Calm text if a tablet is missed", "Alerted first in an emergency", "Your loved one stays in control"],
            '<a class="cc-btn-light" href="?view=signup" target="_self">Set it up together</a>',
            flip=True,
        ).replace('class="cc-row cc-flip"', 'class="cc-row cc-flip" id="families"')
        + "</div>"
        + '<div class="cc-soft" id="features"><div class="cc-wrap"><div class="cc-center">'
        '<div class="cc-kicker">Features</div><div class="cc-title2">Everything in one friendly place</div>'
        '<div class="cc-text">Simple enough for anyone. Smart enough to really help.</div></div><div class="cc-cards4">'
        + box("🗣️", "#CCFBF1", "Just talk", "Ask in your own words. CareConnect listens and answers out loud.")
        + box("💊", "#E0E7FF", "Gentle reminders", "Tablets and appointments, on time, spoken clearly.")
        + box("👪", "#FFE4E6", "Family close by", "Call or message loved ones. Messages always need your OK.")
        + box("🛡️", "#FEF3C7", "Safety first", "In an emergency, your family is alerted straight away.")
        + '</div></div></div>'
        + '<div class="cc-wrap" id="how" style="padding-top:90px"><div class="cc-center"><div class="cc-kicker">How it works</div>'
        '<div class="cc-title2">Up and running in three steps</div></div><div class="cc-cards3">'
        + step(1, "Create your account", "It takes a minute, and a family member can help.")
        + step(2, "Add your details", "Family, medicines from the label, appointments and your routine.")
        + step(3, "Just talk", "Tap the microphone and ask. Reminders arrive by themselves.")
        + '</div></div>'
        + '<div class="cc-wrap" id="help" style="padding-top:100px"><div class="cc-center"><div class="cc-kicker">Help</div>'
        '<div class="cc-title2">Frequently asked questions</div></div><div class="cc-faq">'
        + question("Do I need to be good with technology?",
                   "No. You can just talk to CareConnect, or tap one of the big buttons. A family member can set it up for you.")
        + question("Does CareConnect give medical advice?",
                   "No. It only reads back what is saved, exactly as written on your prescription. "
                   "For questions about medicines, ask your pharmacist or GP, or call NHS 111.")
        + question("What happens in an emergency?",
                   "CareConnect tells you to call 999 and alerts your emergency contacts straight away, one after another.")
        + question("Can it send messages without asking me?",
                   "No. It always reads the message back to you first, and only sends it when you say yes.")
        + '</div></div>'
        + '<div class="cc-cta"><div class="cc-title2">Give someone you love a helping hand.</div>'
        '<div class="cc-text">Create a free account in a minute. You can do it together.</div>'
        '<a class="cc-btn" href="?view=signup" target="_self">Get started, it\'s free</a></div>'
        + '<div class="cc-foot"><div class="cc-wrap"><div class="cc-foot-grid">'
        '<div><b>♥ CareConnect</b>A friendly voice assistant that helps older adults stay independent at home.</div>'
        '<div><b>Product</b><a href="#features">Features</a><a href="#how">How it works</a><a href="#families">For families</a></div>'
        '<div><b>Help</b><a href="#help">Questions</a><a href="?view=login" target="_self">Log in</a>'
        '<a href="?view=signup" target="_self">Create account</a></div>'
        '<div><b>Urgent help</b>Emergency: 999<br>Medical advice: NHS 111</div></div>'
        '<div class="cc-foot-note">© 2026 CareConnect · A student portfolio project with fictional demo data · '
        "Not a replacement for 999 or medical advice · Photos from Unsplash</div></div></div></div>"
    )


def show_auth_side(image: str, alt: str, title: str, text: str) -> None:
    """Show the photo side of the log-in and sign-up pages."""
    html(
        f'<div class="cc-auth"><img src="{image}" alt="{alt}">'
        '<a class="cc-brandmark" href="?" target="_self"><span class="cc-badge-logo">♥</span>'
        '<span class="cc-brandname">CareConnect</span></a>'
        f'<div class="cc-auth-msg"><b>{title}</b><span>{text}</span></div>'
        '<div class="cc-tip"><b>🔒 Safety tip</b><span>CareConnect will never ask for your bank details '
        "or card number. Only enter your password on this page.</span></div></div>"
    )


def show_login_page() -> None:
    """Show the split-screen log-in page."""
    photo_side, form_side = st.columns([1, 1.15])
    with photo_side:
        show_auth_side(LOGIN_PHOTO, "A smiling older woman at home", "Welcome back.",
                       "Log in to see your reminders, talk to CareConnect and stay close to your family.")
    with form_side:
        html(
            '<a class="cc-back" href="?" target="_self">← Back to home</a>'
            '<div class="cc-formhead">Log in to CareConnect</div>'
            f'<div class="cc-formsub">{greeting(datetime.now())}. Use the email and password you signed up with.</div>'
        )
        with st.form("login"):
            email = st.text_input("Email address", placeholder="you@example.com")
            password = st.text_input("Password", type="password", placeholder="Your password")
            if st.form_submit_button("Log in", use_container_width=True):
                user = log_in(email, password)
                if user is None:
                    st.error("Incorrect email or password.")
                else:
                    start_session(user)
                    st.rerun()
        html('<div class="cc-formfoot">New to CareConnect? <a href="?view=signup" target="_self">Create an account</a></div>')


def show_signup_page() -> None:
    """Show the split-screen create-account page."""
    photo_side, form_side = st.columns([1, 1.15])
    with photo_side:
        show_auth_side(SIGNUP_PHOTO, "A child standing beside an older woman", "Stay close to the people you love.",
                       "Create your free account in a minute. A family member can help you set it up.")
    with form_side:
        html(
            '<a class="cc-back" href="?" target="_self">← Back to home</a>'
            '<div class="cc-formhead">Create your free account</div>'
            '<div class="cc-formsub">It only takes a minute.</div>'
        )
        account_type = st.radio(
            "Who is this account for?",
            ["Me: I will use CareConnect", "A family member: I help someone"],
            key="account_type",
        )
        is_family = account_type.startswith("A family")
        with st.form("signup"):
            name = st.text_input("Your full name", placeholder="For example Margaret Williams")
            email = st.text_input("Email address", placeholder="you@example.com")
            password = st.text_input("Password", type="password", placeholder="At least 8 characters")
            code = ""
            if is_family:
                code = st.text_input("Invite code", placeholder="6 letters, for example K7M2QD",
                                     help="Ask the person you help to tap Invite family on their screen.")
            if st.form_submit_button("Create my account", use_container_width=True):
                if not name.strip() or not email.strip() or (is_family and not code.strip()):
                    st.error("Please fill in every box.")
                else:
                    error = register(name, email, password, code)
                    if error:
                        st.error(error)
                    else:
                        st.success("Your account is ready. Please log in.")
        html('<div class="cc-formfoot">Already have an account? <a href="?view=login" target="_self">Log in</a></div>')


# ---------- Voice ----------

def speaking_speed() -> str:
    """Return the speaking speed the user chose in My day."""
    with SessionLocal() as session:
        return get_or_create_preferences(session, st.session_state.user_id).speech_speed


def speak(text: str) -> None:
    """Say the text out loud in the browser."""
    st.audio(text_to_speech(text, speaking_speed()), format="audio/mp3", autoplay=True)


# ---------- Icons (thin line icons, drawn in SVG) ----------

ICON_PATHS = {
    "pill": '<path d="m10.5 20.5 10-10a4.95 4.95 0 1 0-7-7l-10 10a4.95 4.95 0 1 0 7 7Z"/><path d="m8.5 8.5 7 7"/>',
    "calendar": '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
    "cart": '<circle cx="8" cy="21" r="1"/><circle cx="19" cy="21" r="1"/>'
            '<path d="M2.05 2.05h2l2.66 12.42a2 2 0 0 0 2 1.58h9.78a2 2 0 0 0 1.95-1.57l1.65-7.43H5.12"/>',
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/>'
             '<path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    "shield": '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 '
              '6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
    "bell": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "alert": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3"/><path d="M12 9v4M12 17h.01"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2A5.5 5.5 0 '
             '0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
}


def icon(name: str, size: int = 22) -> str:
    """Return a thin line icon as inline SVG."""
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
        f'stroke-linecap="round" stroke-linejoin="round">{ICON_PATHS[name]}</svg>'
    )


def card(icon_name: str, title: str, main: str, sub: str) -> str:
    """Return the HTML for one summary card."""
    return (
        f'<div class="cc-card"><div class="cc-card-head"><span class="cc-card-icon">{icon(icon_name, 20)}</span>'
        f'<span class="cc-title">{escape(title)}</span></div><div class="cc-main">{escape(main)}</div>'
        f'<div class="cc-sub">{escape(sub)}</div></div>'
    )


def chip(text: str, tone: str) -> str:
    """Return a small coloured status label: ok, warn, bad, blue or plain."""
    return f'<span class="cc-chip cc-chip-{tone}">{escape(text)}</span>'


def top_bar(right_text: str) -> None:
    """Show the slim app bar with the logo on the left and the user's initial on the right."""
    initial = escape(st.session_state.user_name[:1].upper())
    html(
        f'<div class="cc-appbar"><div class="cc-appbar-logo"><span class="cc-logo-mark">{icon("heart", 18)}</span>'
        f'CareConnect</div><div class="cc-appbar-right"><span>{escape(right_text)}</span>'
        f'<span class="cc-avatar">{initial}</span></div></div>'
    )


# ---------- Talking to CareConnect ----------

@st.cache_resource
def agent_event_loop() -> asyncio.AbstractEventLoop:
    """One event loop that keeps running for the whole app, so the AI connection is never left on a closed loop."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    return loop


def run_async(coroutine):
    """Run an async job (such as the agent) on the shared event loop and wait for the answer."""
    return asyncio.run_coroutine_threadsafe(coroutine, agent_event_loop()).result()


@st.cache_resource
def background_scheduler():
    """Run the reminder checks every minute inside the app, for hosting that runs only one program."""
    from apscheduler.schedulers.background import BackgroundScheduler

    from backend.services.scheduler import run_checks

    scheduler = BackgroundScheduler()
    scheduler.add_job(run_checks, "cron", second=0)
    scheduler.start()
    return scheduler


if os.getenv("RUN_SCHEDULER_IN_APP", "").lower() == "true":
    background_scheduler()


DEMO_LIMIT_REPLY = (
    "You have reached the message limit for this online demo. Thank you for trying CareConnect! "
    "This is a self-funded personal project, so each visitor gets a limited number of messages."
)


def handle_message(message: str) -> None:
    """Send the user's message to CareConnect and keep the reply for showing and speaking."""
    limit = int(os.getenv("DEMO_MESSAGE_LIMIT", "0") or 0)
    used = st.session_state.get("messages_used", 0)
    if limit and used >= limit:
        st.session_state.chat.append(("user", message))
        st.session_state.chat.append(("assistant", DEMO_LIMIT_REPLY))
        st.session_state.last_actions = []
        st.session_state.to_speak = None
        return
    st.session_state.messages_used = used + 1
    context = CareContext(user_id=st.session_state.user_id, user_name=st.session_state.user_name)
    result = run_async(run_care_agent(context, message))
    st.session_state.chat.append(("user", message))
    st.session_state.chat.append(("assistant", result.reply))
    st.session_state.last_actions = result.actions
    st.session_state.to_speak = result.reply


def send(text: str) -> None:
    """Queue a message from a button, so it is answered at the top of the next page load."""
    st.session_state.pending = text


CALL_DEMO_NOTE = (
    "Demo mode: no real call is made online. In the full version, the phone opens a call to this person."
)
DEMO_NOTE = (
    "Demo mode: in this online version no real phones ring and no messages are sent. "
    "On the full version, each family member's phone rings and they get a Telegram alert."
)


def show_actions(actions: list[dict]) -> None:
    """Show what the phone would do, such as starting a call."""
    for action in actions:
        if action["type"] == "call":
            st.info(f"Calling {action['name']}...", icon=":material/call:")
            if action.get("phone"):
                st.link_button(
                    f"Call {action['name']} now",
                    f"tel:{to_international(action['phone'])}",
                    icon=":material/call:",
                    type="primary",
                    use_container_width=True,
                )
                st.caption("Tap the green button to call from your phone.")
        elif action["type"] == "emergency_calls":
            names = ", then ".join(person["name"] for person in action["contacts"])
            st.error(f"Calling {names}, until someone answers.", icon=":material/emergency:")
            if (not calls_are_enabled() and not telegram_is_enabled()) or not real_alerts_allowed(st.session_state.user_id):
                st.caption(DEMO_NOTE)


# ---------- Simple home for the person using CareConnect ----------

def toggle_panel(name: str) -> None:
    """Open a panel under the main buttons, or close it if it is already open."""
    st.session_state.panel = None if st.session_state.get("panel") == name else name


def start_call(contact_id: int, name: str) -> None:
    """Start a call to a family member (a demo: the real phone call comes with Twilio)."""
    with SessionLocal() as session:
        log_call(session, st.session_state.user_id, contact_id)
    st.session_state.calling = name


def take_dose(medication_id: int, due_at: datetime) -> None:
    """Record that the user took a dose."""
    with SessionLocal() as session:
        mark_dose_taken(session, st.session_state.user_id, medication_id, due_at)


ALARM_SCRIPT = """
<script>
const page = window.parent.document;
const message = __MESSAGE__;
function ring() {
  const audio = new (window.AudioContext || window.webkitAudioContext)();
  [0, 0.25, 0.5].forEach((start) => {
    const tone = audio.createOscillator();
    const volume = audio.createGain();
    tone.frequency.value = 880;
    volume.gain.setValueAtTime(0.0001, audio.currentTime + start);
    volume.gain.exponentialRampToValueAtTime(0.5, audio.currentTime + start + 0.02);
    volume.gain.exponentialRampToValueAtTime(0.0001, audio.currentTime + start + 0.2);
    tone.connect(volume).connect(audio.destination);
    tone.start(audio.currentTime + start);
    tone.stop(audio.currentTime + start + 0.22);
  });
}
if ("Notification" in window.parent) {
  const N = window.parent.Notification;
  const show = () => new N("CareConnect reminder", { body: message, requireInteraction: true });
  if (N.permission === "granted") show();
  else if (N.permission !== "denied") N.requestPermission().then((p) => { if (p === "granted") show(); });
}
let rings = 0;
ring();
const timer = setInterval(() => {
  rings += 1;
  const popupOpen = page.querySelector('[role="dialog"]');
  if (!popupOpen || rings >= 20) { clearInterval(timer); return; }
  ring();
}, 3000);
</script>
"""


@st.dialog("Reminder", width="large")
def show_alarm_popup(texts: list[str]) -> None:
    """A large pop-up for a reminder that has just come due. The alarm keeps ringing until it is closed."""
    for text in texts:
        html(f'<div class="cc-alarm-text">{escape(text)}</div>')
    if st.button("OK, got it", key="alarm-ok", icon=":material/check:", use_container_width=True):
        st.rerun()


def sound_alarm(texts: list[str]) -> None:
    """Ring the alarm, show a computer or phone notification, and open the reminder pop-up."""
    message = json.dumps(" ".join(texts))
    components.html(ALARM_SCRIPT.replace("__MESSAGE__", message), height=0)
    show_alarm_popup(texts)


@st.fragment(run_every="20s")
def show_reminders() -> None:
    """Check for new reminders every 20 seconds, then show the newest one and say it out loud."""
    with SessionLocal() as session:
        notifications = get_new_notifications(session, st.session_state.user_id)
        new_texts = [n.text for n in notifications]
        if notifications:
            mark_delivered(session, notifications)

    if new_texts:
        st.session_state.reminders = (new_texts + st.session_state.reminders)[:5]
        sound_alarm(new_texts)
        speak(" ".join(new_texts))
    if st.session_state.reminders:
        html(
            f'<div class="cc-reminder-card"><span class="cc-reminder-icon">{icon("bell")}</span>'
            f'<div><div class="cc-reminder-label">Reminder</div>'
            f'<div class="cc-reminder-text">{escape(st.session_state.reminders[0])}</div></div></div>'
        )


def show_call_panel(user_id: int) -> None:
    """One clear button for each confirmed family member."""
    with SessionLocal() as session:
        contacts = [c for c in get_contacts(session, user_id) if c.is_verified]
    html('<div class="cc-panel-title">Who would you like to call?</div>')
    if st.session_state.get("calling"):
        st.success(f"Calling {st.session_state.calling}...", icon=":material/call:")
        st.session_state.calling = None
    if not contacts:
        html('<div class="cc-panel-text">No family numbers are saved yet.</div>')
    for contact in contacts:
        st.button(
            f"{contact.name}  ·  {contact.relationship_type.capitalize()}",
            icon=":material/call:",
            key=f"call-{contact.id}",
            on_click=start_call,
            args=(contact.id, contact.name),
            use_container_width=True,
        )


def show_invite_panel(user_id: int) -> None:
    """Make an invite code so a family member can join and help."""
    html(
        '<div class="cc-panel-title">Invite your family</div>'
        '<div class="cc-panel-text">Give this code to your son, daughter or carer. They enter it when they create '
        "their CareConnect account, and can then help with your tablets and appointments.</div>"
    )
    if st.button("Make an invite code", key="make-invite", icon=":material/key:"):
        with SessionLocal() as session:
            st.session_state.invite_code = create_invite_code(session, user_id).code
    if st.session_state.get("invite_code"):
        html(f'<div class="cc-code">{st.session_state.invite_code}</div>'
             '<div class="cc-panel-text">This code works once and lasts 7 days.</div>')
    with SessionLocal() as session:
        helpers = get_family_members(session, user_id)
    if helpers:
        names = ", ".join(escape(h.preferred_name or h.name) for h in helpers)
        html(f'<div class="cc-panel-text">Already helping you: <b>{names}</b></div>')


MIC_STYLE_SCRIPT = """
<script>
const page = window.parent.document;
const css = `
  html, body { margin: 0; height: 100%; overflow: hidden; background: #0F766E; transition: background .2s; }
  body.cc-rec { background: #B42318; }
  #root, #root > span { height: 100%; display: flex; align-items: center; justify-content: center; font-size: 0; }
  button { width: 100%; height: 100%; display: flex; align-items: center; justify-content: center;
           padding: 0; outline: none !important; box-shadow: none !important; }
  svg { color: #FFFFFF !important; width: 100% !important; height: 100% !important; padding: 40px !important;
        box-sizing: border-box !important; overflow: hidden !important; cursor: pointer; }
`;
function styleMicrophone() {
  const frame = page.querySelector('.st-key-mic iframe');
  if (!frame || !frame.contentDocument || !frame.contentDocument.body) return;
  const inner = frame.contentDocument;
  if (!inner.getElementById('cc-mic-style')) {
    const style = inner.createElement('style');
    style.id = 'cc-mic-style';
    style.textContent = css;
    inner.head.appendChild(style);
  }
  const icon = inner.querySelector('svg');
  const recording = !!icon && icon.style.color.replace(/ /g, '') === 'rgb(180,35,24)';
  inner.body.classList.toggle('cc-rec', recording);
  frame.classList.toggle('cc-recording', recording);
}
setInterval(styleMicrophone, 250);
</script>
"""


LISTEN_BUTTON = """
<button id="play" style="border:1.5px solid #0F766E;background:#FFFFFF;color:#0F766E;border-radius:999px;
  padding:9px 18px;font:700 16px 'Plus Jakarta Sans',system-ui,sans-serif;cursor:pointer">
  &#128266; <span id="label">Listen</span></button>
<audio id="voice" src="data:audio/mp3;base64,__AUDIO__"></audio>
<script>
const voice = document.getElementById("voice");
const label = document.getElementById("label");
document.getElementById("play").addEventListener("click", () => {
  if (voice.paused) { voice.currentTime = 0; voice.play(); label.textContent = "Playing..."; }
  else { voice.pause(); label.textContent = "Listen"; }
});
voice.addEventListener("ended", () => { label.textContent = "Listen again"; });
</script>
"""


def show_listen_button() -> None:
    """Speak a new answer by itself where the browser allows it, and always offer a Listen button.

    iPhone and iPad block sound that plays by itself, so the button is how they hear the answer.
    """
    if st.session_state.get("to_speak"):
        sound = text_to_speech(st.session_state.to_speak, speaking_speed())
        st.session_state.to_speak = None
        st.session_state.answer_audio = base64.b64encode(sound).decode("ascii")
        st.audio(sound, format="audio/mp3", autoplay=True)
    if st.session_state.get("answer_audio"):
        with st.container(key="play-answer"):
            components.html(LISTEN_BUTTON.replace("__AUDIO__", st.session_state.answer_audio), height=54)


def show_talk_box() -> None:
    """The big microphone: tap once and speak. It stops by itself when the user stops talking."""
    with st.container(border=True, key="voice-card"):
        heard = live_microphone(key="live-mic", default=None)
        if heard and heard.get("id") != st.session_state.get("last_heard"):
            st.session_state.last_heard = heard.get("id")
            with st.spinner("Thinking..."):
                handle_message(heard["text"])

        if st.session_state.chat:
            said = st.session_state.chat[-2][1]
            reply = st.session_state.chat[-1][1]
            html(
                f'<div class="cc-said">You said: “{escape(said)}”</div>'
                f'<div class="cc-answer"><div class="cc-answer-label">CareConnect</div>'
                f'<div class="cc-answer-text">{escape(reply)}</div></div>'
            )
            show_listen_button()
        show_actions(st.session_state.get("last_actions", []))


def show_today_list(user_id: int) -> None:
    """Everything for today in one list: tablets and appointments, in time order, from the database."""
    now = datetime.now()
    with SessionLocal() as session:
        doses = todays_doses(session, user_id, now)
        appointments = get_appointments(session, user_id)
        reminders = todays_reminders(session, user_id, now)
    todays_appointments = [a for a in appointments if a.starts_at.date() == now.date()]
    later_appointments = [a for a in appointments if a.starts_at.date() > now.date()]

    items = [("dose", dose["due_at"], dose) for dose in doses]
    items += [("appointment", a.starts_at, a) for a in todays_appointments]
    items += [("reminder", r.due_at, r) for r in reminders]
    items.sort(key=lambda item: item[1])

    count = f"{len(items)} thing{'s' if len(items) != 1 else ''}"
    st.session_state.today_total = len(items)
    if not st.session_state.get("today_all"):
        coming = [item for item in items if item[1] >= now.replace(minute=0, second=0, microsecond=0)]
        items = (coming or items)[:3]
    html(f'<div class="cc-section"><span class="cc-section-title">Today</span><span class="cc-section-count">{count}</span></div>')
    with st.container(border=True, key="today-list"):
        if not items:
            html('<div class="cc-empty">Nothing planned for today.</div>')
        for kind, when, item in items:
            time_column, icon_column, text_column, status_column = st.columns(
                [1.1, 0.8, 3.6, 2.6], vertical_alignment="center"
            )
            time_column.markdown(f'<div class="cc-time">{when:%H:%M}</div>', unsafe_allow_html=True)
            if kind == "dose":
                icon_column.markdown(f'<div class="cc-row-icon">{icon("pill")}</div>', unsafe_allow_html=True)
                text_column.markdown(
                    f'<div class="cc-item-title">{escape(item["name"])}</div>'
                    f'<div class="cc-item-sub">{escape(item["dose"])}</div>',
                    unsafe_allow_html=True,
                )
                if item["status"] in ("waiting", "missed"):
                    status_column.button(
                        "I've taken it",
                        icon=":material/check:",
                        key=f"take-{item['medication_id']}-{item['time']}",
                        on_click=take_dose,
                        args=(item["medication_id"], item["due_at"]),
                        use_container_width=True,
                    )
                elif item["status"] == "taken":
                    taken = f"Taken {item['confirmed_at']:%H:%M}" if item["confirmed_at"] else "Taken"
                    status_column.markdown(f'<div class="cc-right">{chip(taken, "ok")}</div>', unsafe_allow_html=True)
                else:
                    status_column.markdown(f'<div class="cc-right">{chip("Later", "plain")}</div>', unsafe_allow_html=True)
            elif kind == "reminder":
                icon_column.markdown(f'<div class="cc-row-icon cc-row-icon-amber">{icon("bell")}</div>',
                                     unsafe_allow_html=True)
                text_column.markdown(
                    f'<div class="cc-item-title">{escape(item.text.capitalize())}</div>'
                    '<div class="cc-item-sub">Your reminder</div>',
                    unsafe_allow_html=True,
                )
                label, tone = ("Done", "plain") if item.delivered_at else ("Reminder", "warn")
                status_column.markdown(f'<div class="cc-right">{chip(label, tone)}</div>', unsafe_allow_html=True)
            else:
                icon_column.markdown(f'<div class="cc-row-icon cc-row-icon-blue">{icon("calendar")}</div>',
                                     unsafe_allow_html=True)
                text_column.markdown(
                    f'<div class="cc-item-title">{escape(item.title)}</div>'
                    f'<div class="cc-item-sub">{escape(item.location or "")}</div>',
                    unsafe_allow_html=True,
                )
                label = "Done" if when < now else "Appointment"
                status_column.markdown(f'<div class="cc-right">{chip(label, "blue")}</div>', unsafe_allow_html=True)

    if later_appointments:
        upcoming = later_appointments[0]
        place = f" · {escape(upcoming.location)}" if upcoming.location else ""
        html(
            '<div class="cc-section"><span class="cc-section-title">Coming up</span></div>'
            f'<div class="cc-coming"><div class="cc-row-icon cc-row-icon-blue">{icon("calendar")}</div><div>'
            f'<div class="cc-item-title">{escape(upcoming.title)}</div>'
            f'<div class="cc-item-sub">{upcoming.starts_at:%A %d %B, %H:%M}{place}</div></div></div>'
        )


def go_to_screen(name: str) -> None:
    """Move between the main screen and the My details page."""
    st.session_state.screen = name
    st.session_state.panel = None


def show_letter_panel() -> None:
    """Explain a photo of any letter in plain words, and read the explanation out loud."""
    with st.container(border=True, key="letter-panel"):
        html('<div class="cc-section">Read a letter</div>')
        st.caption("Take a photo of the whole letter in good light, or choose one from your phone.")
        photo = st.file_uploader(
            "Photo of the letter", type=["jpg", "jpeg", "png", "webp"],
            key="letter-photo", label_visibility="collapsed",
        )
        if photo is None:
            return
        image = photo.getvalue()
        fingerprint = hashlib.sha256(image).hexdigest()
        if st.session_state.get("letter_id") != fingerprint:
            try:
                with st.spinner("Reading the letter..."):
                    st.session_state.letter_text = explain_letter(image, photo.type or "image/jpeg")
            except Exception:
                st.error("Sorry, I couldn't read that letter. Please try again with a clearer photo.")
                return
            st.session_state.letter_id = fingerprint
            speak(st.session_state.letter_text.replace("**", ""))
        st.markdown(st.session_state.letter_text)


def show_simple_home() -> None:
    """The main screen for the older person, exactly as agreed in the design."""
    user_id = st.session_state.user_id
    pending = st.session_state.pop("pending", None)
    if pending:
        with st.spinner("One moment..."):
            handle_message(pending)

    now = datetime.now()
    top_bar(f"{now:%A %d %B}")
    html(f'<div class="cc-hello">{greeting(now)}, {escape(st.session_state.user_name)}</div>')
    show_reminders()
    st.button("Get help now", icon=":material/sos:", key="sos", on_click=send, args=(HELP_MESSAGE,),
              use_container_width=True)
    show_talk_box()

    with st.container(key="type-box"), st.form("type-form", clear_on_submit=True, border=False):
        text_column, send_column = st.columns([6, 1], vertical_alignment="center")
        typed = text_column.text_input("Type a message", placeholder="Type a message", label_visibility="collapsed")
        sent = send_column.form_submit_button("", icon=":material/arrow_upward:", use_container_width=True)
    if sent and typed.strip():
        send(typed.strip())
        st.rerun()

    show_today_list(user_id)
    if st.session_state.get("today_total", 0) > 3:
        showing_all = st.session_state.get("today_all", False)
        label = "Show less" if showing_all else f"See all {st.session_state.today_total}"
        st.button(label, key="small-see-all", on_click=lambda: st.session_state.update(today_all=not showing_all))

    with st.container(key="tiles"):
        first, second = st.columns(2)
        first.button("Call my family", icon=":material/call:", key="tile-call", on_click=toggle_panel,
                     args=("call",), use_container_width=True)
        second.button("Read a letter", icon=":material/description:", key="tile-letter", on_click=toggle_panel,
                      args=("letter",), use_container_width=True)
        third, fourth = st.columns(2)
        third.button("Invite family", icon=":material/group_add:", key="tile-invite", on_click=toggle_panel,
                     args=("invite",), use_container_width=True)
        fourth.button("My details", icon=":material/settings:", key="tile-details", on_click=go_to_screen,
                      args=("details",), use_container_width=True)

    panel = st.session_state.get("panel")
    if panel == "call":
        show_call_panel(user_id)
    elif panel == "invite":
        show_invite_panel(user_id)
    elif panel == "letter":
        show_letter_panel()

    if st.button("Log out", key="small-logout"):
        st.session_state.clear()
        st.rerun()

def show_details_page() -> None:
    """A separate page where the user adds and changes their own details at any time."""
    user_id = st.session_state.user_id
    top_bar("My details")
    st.button("Back", icon=":material/arrow_back:", key="small-back", on_click=go_to_screen, args=("home",))
    html(
        '<div class="cc-hello">My details</div>'
        '<div class="cc-page-sub">Add or change anything at any time. CareConnect uses this for your reminders.</div>'
    )
    show_details_tabs(user_id)


SETUP_STEPS = [
    ("Your family", "Add the people CareConnect can call for you. Tick the box for anyone to call in an emergency."),
    ("Your tablets", "Copy each medicine exactly from the label on the box, with the times you take it."),
    ("Your appointments", "Add any appointments coming up, such as the GP, dentist or hospital."),
    ("Your day", "Choose when you would like your morning briefing and your evening check-in."),
]


def needs_setup(user_id: int) -> bool:
    """A new account with no family and no tablets saved yet goes through the setup steps first."""
    if st.session_state.get("setup_done"):
        return False
    with SessionLocal() as session:
        return not get_contacts(session, user_id) and not get_medications(session, user_id)


def next_setup_step() -> None:
    """Go to the next setup step, or finish."""
    step = st.session_state.get("setup_step", 0) + 1
    if step >= len(SETUP_STEPS):
        st.session_state.setup_done = True
        st.session_state.setup_step = 0
    else:
        st.session_state.setup_step = step


def finish_setup() -> None:
    """Skip the rest of the setup. Everything can still be added later in My details."""
    st.session_state.setup_done = True


def show_setup() -> None:
    """First-time setup after creating an account: four short steps, one at a time."""
    user_id = st.session_state.user_id
    step = st.session_state.get("setup_step", 0)
    title, text = SETUP_STEPS[step]
    top_bar(f"Step {step + 1} of {len(SETUP_STEPS)}")
    html(
        f'<div class="cc-progress"><div style="width:{(step + 1) / len(SETUP_STEPS) * 100:.0f}%"></div></div>'
        f'<div class="cc-hello">{title}</div><div class="cc-page-sub">{text}</div>'
    )
    if step == 0:
        show_family_tab(user_id)
    elif step == 1:
        show_medicines_tab(user_id)
    elif step == 2:
        show_appointments_tab(user_id)
    else:
        show_my_day_tab(user_id)

    skip, next_column = st.columns([1, 1])
    skip.button("Finish later", key="small-skip", on_click=finish_setup, use_container_width=True)
    last = step == len(SETUP_STEPS) - 1
    next_column.button("Finish" if last else "Next", icon=":material/arrow_forward:", key="setup-next",
                       on_click=next_setup_step, use_container_width=True)


# ---------- Details: family, medicines, appointments, shopping, routine ----------

def row(title: str, subtitle: str, badges: str = "") -> str:
    """Return the HTML for one item in a details list."""
    return f'<div class="cc-row-title">{title}{badges}</div><div class="cc-row-sub">{subtitle}</div>'


def show_family_tab(user_id: int) -> None:
    """List, add, confirm and remove family contacts."""
    with SessionLocal() as session:
        contacts = get_contacts(session, user_id)
        for contact in contacts:
            with st.container(border=True):
                text_column, confirm_column, remove_column = st.columns([5, 1.6, 1.3], vertical_alignment="center")
                badges = chip("Confirmed", "ok") if contact.is_verified else chip("Not confirmed", "warn")
                if contact.emergency_order:
                    badges += chip(f"Emergency contact {contact.emergency_order}", "bad")
                text_column.markdown(
                    row(escape(contact.name), escape(contact.relationship_type.capitalize()), badges), unsafe_allow_html=True
                )
                if not contact.is_verified and confirm_column.button("Confirm", key=f"verify-{contact.id}", use_container_width=True):
                    update_contact(session, contact, {"is_verified": True})
                    st.rerun()
                if remove_column.button("Remove", key=f"remove-contact-{contact.id}", use_container_width=True):
                    delete_contact(session, contact)
                    st.rerun()
        next_order = max([c.emergency_order or 0 for c in contacts], default=0) + 1

    with st.form("add_contact", clear_on_submit=True):
        st.markdown("#### Add someone")
        name = st.text_input("Name")
        relationship = st.text_input("Relationship, for example daughter or carer")
        phone = st.text_input("UK phone number")
        in_emergency = st.checkbox("Call this person in an emergency")
        if st.form_submit_button("Add person"):
            clean_phone = clean(normalise_uk_phone, phone)
            if not name.strip() or not relationship.strip() or clean_phone is None:
                st.error("Please enter a name, a relationship and a valid UK phone number.")
            else:
                with SessionLocal() as session:
                    contact = add_contact(session, user_id, name.strip(), relationship.strip().lower(), clean_phone)
                    if in_emergency:
                        update_contact(session, contact, {"emergency_order": next_order})
                st.rerun()
    st.caption("In the real app, a new number is confirmed with a text message code before it can be called.")


def show_medicines_tab(user_id: int) -> None:
    """List, add and stop medicines."""
    with SessionLocal() as session:
        for medication in get_medications(session, user_id):
            with st.container(border=True):
                text_column, button_column = st.columns([5, 1.6], vertical_alignment="center")
                times = ", ".join(s.time_of_day for s in medication.schedules)
                extra = f" · {escape(medication.instructions)}" if medication.instructions else ""
                text_column.markdown(
                    row(escape(medication.name), f"{escape(medication.dose)}{extra} · {times}"), unsafe_allow_html=True
                )
                if button_column.button("Stop", key=f"stop-{medication.id}", use_container_width=True):
                    stop_medication(session, medication)
                    st.rerun()

    with st.form("add_medicine", clear_on_submit=True):
        st.markdown("#### Add a medicine")
        st.caption("Copy the details exactly from the prescription label. CareConnect never changes a dose.")
        name = st.text_input("Medicine name")
        dose = st.text_input("Dose, for example 1 tablet")
        instructions = st.text_input("Instructions, for example with food (optional)")
        times_text = st.text_input("Times, separated by commas, for example 08:00, 20:00")
        if st.form_submit_button("Add medicine"):
            times = [clean(normalise_time, t) for t in times_text.split(",") if t.strip()]
            if not name.strip() or not dose.strip() or not times or None in times:
                st.error("Please enter a name, a dose and real times, like 08:00.")
            else:
                with SessionLocal() as session:
                    add_medication(session, user_id, name.strip(), dose.strip(), instructions.strip() or None, sorted(set(times)))
                st.rerun()


def show_appointments_tab(user_id: int) -> None:
    """List, add and remove appointments."""
    with SessionLocal() as session:
        for appointment in get_appointments(session, user_id):
            with st.container(border=True):
                text_column, button_column = st.columns([5, 1.6], vertical_alignment="center")
                place = f" · {escape(appointment.location)}" if appointment.location else ""
                text_column.markdown(
                    row(escape(appointment.title), f"{appointment.starts_at:%A %d %B, %H:%M}{place}"), unsafe_allow_html=True
                )
                if button_column.button("Remove", key=f"remove-appointment-{appointment.id}", use_container_width=True):
                    delete_appointment(session, appointment)
                    st.rerun()

    with st.form("add_appointment", clear_on_submit=True):
        st.markdown("#### Add an appointment")
        title = st.text_input("What is it? For example GP or dentist")
        day = st.date_input("Date")
        at_time = st.time_input("Time", value=time(10, 0))
        location = st.text_input("Where? (optional)")
        if st.form_submit_button("Add appointment"):
            starts_at = datetime.combine(day, at_time)
            if not title.strip():
                st.error("Please say what the appointment is.")
            elif starts_at <= datetime.now():
                st.error("The appointment must be in the future.")
            else:
                with SessionLocal() as session:
                    add_appointment(session, user_id, title.strip(), starts_at, location.strip() or None, None)
                st.rerun()


def show_shopping_tab(user_id: int) -> None:
    """List, add and remove shopping list items."""
    with SessionLocal() as session:
        items = get_shopping_items(session, user_id)
        existing = {item.name.lower() for item in items}
        for item in items:
            with st.container(border=True):
                text_column, button_column = st.columns([5, 1.6], vertical_alignment="center")
                amount = escape(item.quantity) if item.quantity else "No amount given"
                text_column.markdown(row(escape(item.name.capitalize()), amount), unsafe_allow_html=True)
                if button_column.button("Bought", key=f"bought-{item.id}", use_container_width=True):
                    remove_shopping_item(session, item)
                    st.rerun()

    with st.form("add_item", clear_on_submit=True):
        st.markdown("#### Add to the list")
        name = st.text_input("Item")
        quantity = st.text_input("How much? (optional)")
        if st.form_submit_button("Add to list"):
            item_name = name.strip().lower()
            if not item_name:
                st.error("Please enter an item.")
            elif item_name in existing:
                st.warning(f"{item_name} is already on the list.")
            else:
                with SessionLocal() as session:
                    add_shopping_item(session, user_id, item_name, quantity.strip() or None)
                st.rerun()


def show_my_day_tab(user_id: int) -> None:
    """Change speaking speed, volume, interests, briefing time and check-in time."""
    with SessionLocal() as session:
        preferences = get_or_create_preferences(session, user_id)
        speeds = ["slow", "normal", "fast"]
        volumes = ["quiet", "normal", "loud"]
        briefing = datetime.strptime(preferences.daily_briefing_time or "08:00", "%H:%M").time()
        check_in = datetime.strptime(preferences.check_in_time or "20:00", "%H:%M").time()

        with st.form("my_day"):
            st.markdown("#### Daily routine")
            speed = st.selectbox("Speaking speed", speeds, index=speeds.index(preferences.speech_speed))
            volume = st.selectbox("Volume", volumes, index=volumes.index(preferences.volume))
            interests = st.text_input("Things they enjoy", value=preferences.interests or "")
            briefing_time = st.time_input("Morning briefing time", value=briefing)
            check_in_time = st.time_input("Evening check-in time", value=check_in)
            if st.form_submit_button("Save"):
                update_preferences(
                    session,
                    preferences,
                    {
                        "speech_speed": speed,
                        "volume": volume,
                        "interests": interests.strip() or None,
                        "daily_briefing_time": briefing_time.strftime("%H:%M"),
                        "check_in_time": check_in_time.strftime("%H:%M"),
                    },
                )
                st.success("Saved.")


def show_details_tabs(user_id: int) -> None:
    """Tabs to add or change family, medicines, appointments, shopping and the daily routine."""
    family, medicines, appointments, shopping, routine = st.tabs(
        ["Family", "Medicines", "Appointments", "Shopping", "Routine"]
    )
    with family:
        show_family_tab(user_id)
    with medicines:
        show_medicines_tab(user_id)
    with appointments:
        show_appointments_tab(user_id)
    with shopping:
        show_shopping_tab(user_id)
    with routine:
        show_my_day_tab(user_id)


# ---------- Family dashboard ----------

def mark_safe(person_id: int) -> None:
    """Close the emergency once a family member has checked on the person."""
    with SessionLocal() as session:
        resolve_emergencies(session, person_id)


def show_link_form(key: str) -> None:
    """Let a family member link to another person with an invite code."""
    with st.form(key, clear_on_submit=True):
        st.markdown("#### Link to someone you help")
        code = st.text_input("Invite code", placeholder="6 letters, for example K7M2QD")
        if st.form_submit_button("Link"):
            with SessionLocal() as session:
                error = redeem_invite_code(session, st.session_state.user_id, code)
            if error:
                st.error(error)
            else:
                st.session_state.is_family = True
                st.rerun()


def show_family_dashboard() -> None:
    """The family member's view: how the person they help is doing, and every setting."""
    with SessionLocal() as session:
        people = get_people_i_help(session, st.session_state.user_id)

    bar, log_out = st.columns([5, 1.3], vertical_alignment="center")
    with bar:
        top_bar("Family account")
    if log_out.button("Log out", icon=":material/logout:", key="family-logout", use_container_width=True):
        st.session_state.clear()
        st.rerun()

    if not people:
        st.info("You are not linked to anyone yet. Ask the person you help for their invite code.")
        show_link_form("first-link")
        return

    names = {person.id: person.preferred_name or person.name for person in people}
    person_id = people[0].id
    if len(people) > 1:
        person_id = st.selectbox("Who are you checking on?", list(names), format_func=names.get)
    name = names[person_id]
    now = datetime.now()

    with SessionLocal() as session:
        emergency = get_open_emergency(session, person_id)
        doses = todays_doses(session, person_id, now)
        upcoming = [a for a in get_appointments(session, person_id) if a.starts_at > now]
        items = get_shopping_items(session, person_id)
        contacts = get_contacts(session, person_id)

    html(f'<div class="cc-page-title">{escape(name)} today</div><div class="cc-page-sub">{now:%A %d %B %Y}</div>')
    if emergency is not None:
        alert, button = st.columns([4, 1.5], vertical_alignment="center")
        alert.markdown(
            f'<div class="cc-alert"><span class="cc-alert-icon">{icon("alert")}</span><div>'
            f"<b>Emergency alert at {emergency.started_at:%H:%M}</b>"
            f"<span>{escape(name)} has not said they are safe yet. Please check on them now.</span></div></div>",
            unsafe_allow_html=True,
        )
        button.button("Mark as safe", icon=":material/check:", key="mark-safe", on_click=mark_safe,
                      args=(person_id,), use_container_width=True)

    taken = sum(1 for d in doses if d["status"] == "taken")
    missed = sum(1 for d in doses if d["status"] in ("missed", "waiting"))
    tablets_card = card("pill", "Tablets today", f"{taken} of {len(doses)} taken",
                        f"{missed} not confirmed" if missed else "All on track")
    if upcoming:
        next_card = card("calendar", "Next appointment", f"{upcoming[0].starts_at:%a %d %b, %H:%M}", upcoming[0].title)
    else:
        next_card = card("calendar", "Next appointment", "Nothing booked", "Add one in Appointments")
    shopping_card = card("cart", "Shopping list", f"{len(items)} items",
                         ", ".join(i.name for i in items[:3]) or "Empty")
    safety_card = card("shield", "Safety", "Alert open" if emergency else "No alerts",
                       f"{sum(1 for c in contacts if c.emergency_order)} emergency contacts")
    html(f'<div class="cc-grid">{tablets_card}{next_card}{shopping_card}{safety_card}</div>')

    today_tab, history_tab, family, medicines, appointments, shopping, routine, link = st.tabs(
        ["Today", "History", "Family", "Medicines", "Appointments", "Shopping", "Routine", "Link someone"]
    )
    with today_tab:
        if not doses:
            st.caption("No tablets saved yet. Add them in the Medicines tab.")
        for dose in doses:
            status = {
                "taken": chip(f"Taken {dose['confirmed_at']:%H:%M}" if dose["confirmed_at"] else "Taken", "ok"),
                "waiting": chip("Due, not confirmed", "warn"),
                "missed": chip("Missed", "bad"),
                "later": chip("Later today", "plain"),
            }[dose["status"]]
            with st.container(border=True):
                st.markdown(row(f"{escape(dose['time'])}  {escape(dose['name'])}", escape(dose["dose"]), status),
                            unsafe_allow_html=True)
    with history_tab:
        with SessionLocal() as session:
            history = recent_dose_history(session, person_id)
        if not history:
            st.caption("No tablet records in the last 7 days.")
        for log, medicine in history:
            status = {"taken": chip("Taken", "ok"), "missed": chip("Missed", "bad")}.get(log.status, chip("No answer", "warn"))
            when = f" · confirmed {log.confirmed_at:%H:%M}" if log.confirmed_at else ""
            with st.container(border=True):
                st.markdown(row(escape(medicine), f"{log.due_at:%a %d %b, %H:%M}{when}", status), unsafe_allow_html=True)
    with family:
        show_family_tab(person_id)
    with medicines:
        show_medicines_tab(person_id)
    with appointments:
        show_appointments_tab(person_id)
    with shopping:
        show_shopping_tab(person_id)
    with routine:
        show_my_day_tab(person_id)
    with link:
        show_link_form("more-links")


# ---------- Main ----------

if not logged_in:
    view = st.query_params.get("view", "home")
    if view == "login":
        show_login_page()
    elif view == "signup":
        show_signup_page()
    else:
        show_home_page()
elif st.session_state.get("is_family"):
    show_family_dashboard()
elif needs_setup(st.session_state.user_id):
    show_setup()
elif st.session_state.get("screen") == "details":
    show_details_page()
else:
    show_simple_home()