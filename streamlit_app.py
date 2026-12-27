"""CareConnect web app: a welcoming home page, log in and sign up, a daily dashboard, voice chat and personal details."""

import asyncio
import hashlib
from datetime import datetime, time, timedelta
from html import escape
from pathlib import Path

import streamlit as st
from sqlalchemy import select

from backend.database import models  # noqa: F401  registers the tables with Base
from backend.database.connection import Base, SessionLocal, engine
from backend.database.models import User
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
    remove_shopping_item,
    stop_medication,
    update_contact,
    update_preferences,
)
from backend.memory.session import CareContext
from backend.orchestrator import run_care_agent
from backend.safety.permissions import hash_password, verify_password
from backend.safety.validation import normalise_time, normalise_uk_phone
from backend.services.notification_service import get_new_notifications, mark_delivered
from backend.services.voice_service import speech_to_text, text_to_speech

Base.metadata.create_all(engine)

PAGES = ["🏠 Today", "🗣️ Talk", "📋 My details"]
STYLES = Path(__file__).parent / "styles.css"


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
    initial_sidebar_state="expanded" if logged_in else "collapsed",
)
st.markdown(f"<style>{STYLES.read_text()}</style>", unsafe_allow_html=True)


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


def ask(text: str) -> None:
    """Send a one-tap question to CareConnect and open the Talk page."""
    st.session_state.pending = text
    st.session_state.page = PAGES[1]


def clean(check, value: str) -> str | None:
    """Run a phone or time check and return None instead of an error for bad input."""
    try:
        return check(value)
    except ValueError:
        return None


def card(icon: str, colour: str, title: str, main: str, sub: str) -> str:
    """Return the HTML for one summary card on the Today page."""
    return (
        f'<div class="cc-card"><div class="cc-icon" style="background:{colour}">{icon}</div>'
        f'<div class="cc-title">{escape(title)}</div><div class="cc-main">{escape(main)}</div>'
        f'<div class="cc-sub">{escape(sub)}</div></div>'
    )


# ---------- Accounts ----------

def log_in(email: str, password: str) -> User | None:
    """Return the user if the email and password are correct, otherwise None."""
    with SessionLocal() as session:
        user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is not None and verify_password(password, user.password_hash):
        return user
    return None


def register(name: str, email: str, password: str) -> str | None:
    """Create an account. Return an error message, or None if it worked."""
    email = email.strip().lower()
    if len(password) < 8:
        return "Please choose a password with at least 8 characters."
    with SessionLocal() as session:
        if session.scalar(select(User).where(User.email == email)) is not None:
            return "An account with this email already exists."
        session.add(
            User(
                name=name.strip(),
                preferred_name=name.strip().split()[0],
                email=email,
                password_hash=hash_password(password),
            )
        )
        session.commit()
    return None


def start_session(user: User) -> None:
    """Remember who is logged in for this browser."""
    st.session_state.user_id = user.id
    st.session_state.user_name = user.preferred_name or user.name
    st.session_state.chat = []
    st.session_state.reminders = []
    st.session_state.page = PAGES[0]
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
            '<div class="cc-formsub">Just three details and you are ready.</div>'
        )
        with st.form("signup"):
            name = st.text_input("Your full name", placeholder="For example Margaret Williams")
            email = st.text_input("Email address", placeholder="you@example.com")
            password = st.text_input("Password", type="password", placeholder="At least 8 characters")
            if st.form_submit_button("Create my account", use_container_width=True):
                if not name.strip() or not email.strip():
                    st.error("Please fill in every box.")
                else:
                    error = register(name, email, password)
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


# ---------- Today page ----------

def next_medicine_time(session, user_id: int, now: datetime):
    """Return the next due time, medicine name and dose, or None if no medicines are saved."""
    upcoming = []
    for medication in get_medications(session, user_id):
        for schedule in medication.schedules:
            hours, minutes = map(int, schedule.time_of_day.split(":"))
            due = now.replace(hour=hours, minute=minutes, second=0, microsecond=0)
            if due <= now:
                due += timedelta(days=1)
            upcoming.append((due, medication.name, medication.dose))
    return min(upcoming, key=lambda item: item[0]) if upcoming else None


def show_today_page() -> None:
    """Show the user's day at a glance, with one-tap actions."""
    now = datetime.now()
    user_id = st.session_state.user_id

    with SessionLocal() as session:
        medicine = next_medicine_time(session, user_id, now)
        upcoming = [a for a in get_appointments(session, user_id) if a.starts_at > now]
        next_appointment = (upcoming[0].starts_at, upcoming[0].title, upcoming[0].location) if upcoming else None
        items = [item.name for item in get_shopping_items(session, user_id)]
        contacts = get_contacts(session, user_id)
        family = [(c.name, c.relationship_type) for c in contacts if c.is_verified][:3]
        emergency_count = sum(1 for c in contacts if c.emergency_order)

    pills = ""
    if medicine:
        pills += f'<span class="cc-pill">💊 Next tablet {medicine[0]:%H:%M}</span>'
    if next_appointment:
        pills += f'<span class="cc-pill">📅 {escape(next_appointment[1])} on {next_appointment[0]:%A}</span>'
    html(
        f'<div class="cc-hero"><div class="cc-hero-small">{now:%A %d %B %Y}</div>'
        f'<div class="cc-hero-title">{greeting(now)}, {escape(st.session_state.user_name)} 👋</div>'
        f'<div class="cc-hero-sub">Here is your day at a glance. Tap a tile or just talk to me.</div>{pills}</div>'
    )

    if medicine:
        due, name, dose = medicine
        day = "today" if due.date() == now.date() else "tomorrow"
        medicine_card = card("💊", "#CCFBF1", "Next tablet", f"{due:%H:%M} {day}", f"{name} · {dose}")
    else:
        medicine_card = card("💊", "#CCFBF1", "Next tablet", "None saved", "Add them in My details")
    if next_appointment:
        starts_at, title, location = next_appointment
        where = f" · {location}" if location else ""
        appointment_card = card("📅", "#E0E7FF", "Next appointment", f"{starts_at:%a %d %b, %H:%M}", f"{title}{where}")
    else:
        appointment_card = card("📅", "#E0E7FF", "Next appointment", "Nothing booked", "Add one in My details")
    shopping_text = ", ".join(items[:3]) + ("…" if len(items) > 3 else "") if items else "Your list is empty"
    shopping_card = card("🛒", "#FEF3C7", "Shopping list", f"{len(items)} items", shopping_text)
    family_card = card("👪", "#FFE4E6", "Family", f"{len(contacts)} people", f"{emergency_count} on the emergency list")
    html(f'<div class="cc-grid">{medicine_card}{appointment_card}{shopping_card}{family_card}</div>')

    st.markdown("### What would you like to do?")
    tiles = [
        ("💊  When is my next tablet?", "When is my next tablet?"),
        ("📅  What do I have today?", "What do I have today?"),
        ("🛒  What's on my shopping list?", "What's on my shopping list?"),
        ("👪  Who can I call?", "Who can I call?"),
    ]
    columns = st.columns(2)
    for index, (label, question) in enumerate(tiles):
        columns[index % 2].button(label, key=f"tile-{index}", on_click=ask, args=(question,), use_container_width=True)

    if family:
        st.markdown("### Call your family")
        call_columns = st.columns(3)
        for index, (person, relationship) in enumerate(family):
            call_columns[index].button(
                f"📞  {person.split()[0]} · {relationship}",
                key=f"call-{index}",
                on_click=ask,
                args=(f"Call {person}",),
                use_container_width=True,
            )


# ---------- Talk page ----------

def handle_message(message: str) -> None:
    """Send the user's message to CareConnect and keep the reply for showing and speaking."""
    context = CareContext(user_id=st.session_state.user_id, user_name=st.session_state.user_name)
    result = asyncio.run(run_care_agent(context, message))
    st.session_state.chat.append(("user", message))
    st.session_state.chat.append(("assistant", result.reply))
    st.session_state.last_actions = result.actions
    st.session_state.to_speak = result.reply


def show_actions(actions: list[dict]) -> None:
    """Show what the phone would do, such as starting a call."""
    for action in actions:
        if action["type"] == "call":
            st.info(f"📞 Calling {action['name']}...")
        elif action["type"] == "emergency_calls":
            names = ", then ".join(person["name"] for person in action["contacts"])
            st.error(f"🚨 Emergency: calling {names}, until someone answers.")


def show_talk_page() -> None:
    """Let the user speak, type or tap to talk to CareConnect, and hear the answer."""
    pending = st.session_state.pop("pending", None)
    if pending:
        with st.spinner("Thinking..."):
            handle_message(pending)

    html(
        f'<div class="cc-hero"><div class="cc-hero-title">🗣️ Talk to me, {escape(st.session_state.user_name)}</div>'
        '<div class="cc-hero-sub">Tap the microphone and speak, tap a question, or type at the bottom.</div></div>'
    )
    st.button("🆘   I need help now", key="sos", on_click=ask, args=("This is an emergency, I need help",),
              use_container_width=True)

    chips = ["When is my next tablet?", "What do I have tomorrow?", "Call my daughter", "Add milk to my list"]
    chip_columns = st.columns(len(chips))
    for index, chip in enumerate(chips):
        chip_columns[index].button(chip, key=f"chip-{index}", on_click=ask, args=(chip,), use_container_width=True)

    audio = st.audio_input("🎤 Tap to speak")
    if audio is not None:
        data = audio.getvalue()
        fingerprint = hashlib.sha256(data).hexdigest()
        if fingerprint != st.session_state.get("last_audio"):
            st.session_state.last_audio = fingerprint
            with st.spinner("Listening..."):
                message = speech_to_text(data)
            if message:
                with st.spinner("Thinking..."):
                    handle_message(message)

    typed = st.chat_input("Type your message here")
    if typed:
        with st.spinner("Thinking..."):
            handle_message(typed)

    for role, text in st.session_state.chat:
        with st.chat_message(role, avatar="🙂" if role == "user" else "💙"):
            st.write(text)

    show_actions(st.session_state.get("last_actions", []))
    if st.session_state.get("to_speak"):
        speak(st.session_state.to_speak)
        st.session_state.to_speak = None


# ---------- Reminders ----------

@st.fragment(run_every="20s")
def show_reminders() -> None:
    """Check for new reminders every 20 seconds, then show and speak them."""
    with SessionLocal() as session:
        notifications = get_new_notifications(session, st.session_state.user_id)
        new_texts = [n.text for n in notifications]
        if notifications:
            mark_delivered(session, notifications)

    if new_texts:
        st.session_state.reminders = (new_texts + st.session_state.reminders)[:5]
        speak(" ".join(new_texts))

    st.markdown("### 🔔 Reminders")
    if not st.session_state.reminders:
        st.caption("No reminders yet.")
    for text in st.session_state.reminders:
        html(f'<div class="cc-reminder">{escape(text)}</div>')


# ---------- My details page ----------

def row(title: str, subtitle: str, badges: str = "") -> str:
    """Return the HTML for one item in a My details list."""
    return f'<div class="cc-row-title">{title}{badges}</div><div class="cc-row-sub">{subtitle}</div>'


def show_family_tab(user_id: int) -> None:
    """List, add, confirm and remove family contacts."""
    with SessionLocal() as session:
        contacts = get_contacts(session, user_id)
        for contact in contacts:
            with st.container(border=True):
                text_column, confirm_column, remove_column = st.columns([5, 1.6, 1.3], vertical_alignment="center")
                badges = (
                    '<span class="cc-badge cc-ok">✅ confirmed</span>'
                    if contact.is_verified
                    else '<span class="cc-badge cc-warn">⚠️ not confirmed</span>'
                )
                if contact.emergency_order:
                    badges += f'<span class="cc-badge cc-sos">🚨 emergency {contact.emergency_order}</span>'
                text_column.markdown(
                    row(f"👤 {escape(contact.name)}", escape(contact.relationship_type), badges), unsafe_allow_html=True
                )
                if not contact.is_verified and confirm_column.button("Confirm", key=f"verify-{contact.id}", use_container_width=True):
                    update_contact(session, contact, {"is_verified": True})
                    st.rerun()
                if remove_column.button("Remove", key=f"remove-contact-{contact.id}", use_container_width=True):
                    delete_contact(session, contact)
                    st.rerun()
        next_order = max([c.emergency_order or 0 for c in contacts], default=0) + 1

    with st.form("add_contact", clear_on_submit=True):
        st.markdown("#### ➕ Add someone")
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
                    row(f"💊 {escape(medication.name)}", f"{escape(medication.dose)}{extra} · ⏰ {times}"),
                    unsafe_allow_html=True,
                )
                if button_column.button("Stop", key=f"stop-{medication.id}", use_container_width=True):
                    stop_medication(session, medication)
                    st.rerun()

    with st.form("add_medicine", clear_on_submit=True):
        st.markdown("#### ➕ Add a medicine")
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
                place = f" · 📍 {escape(appointment.location)}" if appointment.location else ""
                text_column.markdown(
                    row(f"📅 {escape(appointment.title)}", f"{appointment.starts_at:%A %d %B, %H:%M}{place}"),
                    unsafe_allow_html=True,
                )
                if button_column.button("Remove", key=f"remove-appointment-{appointment.id}", use_container_width=True):
                    delete_appointment(session, appointment)
                    st.rerun()

    with st.form("add_appointment", clear_on_submit=True):
        st.markdown("#### ➕ Add an appointment")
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
                text_column.markdown(row(f"🛒 {escape(item.name)}", amount), unsafe_allow_html=True)
                if button_column.button("Bought ✓", key=f"bought-{item.id}", use_container_width=True):
                    remove_shopping_item(session, item)
                    st.rerun()

    with st.form("add_item", clear_on_submit=True):
        st.markdown("#### ➕ Add to the list")
        name = st.text_input("Item")
        quantity = st.text_input("How much? (optional)")
        if st.form_submit_button("Add to list"):
            item_name = name.strip().lower()
            if not item_name:
                st.error("Please enter an item.")
            elif item_name in existing:
                st.warning(f"{item_name} is already on your list.")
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
            st.markdown("#### ☀️ How I help you each day")
            speed = st.selectbox("How fast should I speak?", speeds, index=speeds.index(preferences.speech_speed))
            volume = st.selectbox("How loud?", volumes, index=volumes.index(preferences.volume))
            interests = st.text_input("Things you enjoy", value=preferences.interests or "")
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


def show_details_page() -> None:
    """Show the user's details in tabs, so they can be added and changed at any time."""
    html(
        '<div class="cc-hero"><div class="cc-hero-title">📋 My details</div>'
        '<div class="cc-hero-sub">Add or change anything at any time. Life changes, and so can this.</div></div>'
    )
    user_id = st.session_state.user_id
    family, medicines, appointments, shopping, my_day = st.tabs(
        ["👪 Family", "💊 Medicines", "📅 Appointments", "🛒 Shopping", "☀️ My day"]
    )
    with family:
        show_family_tab(user_id)
    with medicines:
        show_medicines_tab(user_id)
    with appointments:
        show_appointments_tab(user_id)
    with shopping:
        show_shopping_tab(user_id)
    with my_day:
        show_my_day_tab(user_id)


# ---------- Main ----------

if not logged_in:
    view = st.query_params.get("view", "home")
    if view == "login":
        show_login_page()
    elif view == "signup":
        show_signup_page()
    else:
        show_home_page()
else:
    with st.sidebar:
        html(
            '<div class="cc-brand">💙 CareConnect</div>'
            f'<div class="cc-user">👤 Logged in as <b>{escape(st.session_state.user_name)}</b></div>'
        )
        page = st.radio("Go to", PAGES, key="page", label_visibility="collapsed")
        show_reminders()
        if st.button("Log out", use_container_width=True):
            st.session_state.clear()
            st.rerun()

    if page == PAGES[0]:
        show_today_page()
    elif page == PAGES[1]:
        show_talk_page()
    else:
        show_details_page()