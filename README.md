# CareConnect AI

**A voice-first AI assistant that helps older adults manage daily life, and keeps their family informed.**

> **About this project.** I designed and built CareConnect myself as a **real product**: a voice assistant that helps older adults live more independently and gives their families peace of mind. This version is a **working prototype** with fictional demo data. I'm looking for **partners, sponsors and organisations** who share this vision and want to help take it further, from a funded pilot to a full product. It is not a medical device and does not give medical advice. In an emergency, always call 999.

**🌐 Try it online: [careconnect-ai.streamlit.app](https://careconnect-ai.streamlit.app)** (demo mode)

![Home screen](docs/screenshots/home.png)

| The older person's screen | Family dashboard |
|---|---|
| ![My details](docs/screenshots/details.png) | ![Family dashboard](docs/screenshots/family.png) |

**Real family alerts on Telegram** (emergencies and messages from the older person):

![Telegram alerts](docs/screenshots/telegram.png)

---

## Contents

1. [The problem](#the-problem)
2. [What CareConnect does](#what-careconnect-does)
   - [The vision](#the-vision)
3. [Who uses it](#who-uses-it)
4. [A day with CareConnect](#a-day-with-careconnect)
5. [Features in detail](#features-in-detail)
6. [How it works](#how-it-works)
7. [The agent and its tools](#the-agent-and-its-tools)
8. [Safety design](#safety-design)
9. [The emergency flow](#the-emergency-flow)
10. [Reminders and the scheduler](#reminders-and-the-scheduler)
11. [Voice](#voice)
12. [Family accounts and invite codes](#family-accounts-and-invite-codes)
13. [Data and security](#data-and-security)
14. [Safety evaluation](#safety-evaluation)
15. [Real services: Twilio and Telegram](#real-services-twilio-and-telegram)
16. [Why the online version is a demo](#why-the-online-version-is-a-demo)
17. [Tech stack and why](#tech-stack-and-why)
18. [Run it locally](#run-it-locally)
19. [Project structure](#project-structure)
20. [Limitations](#limitations)
21. [Future work](#future-work)
22. [What I learned](#what-i-learned)
23. [Work with me](#work-with-me)

---

## The problem

Many older people live alone and find modern technology hard to use. Small, everyday things become stressful:

- remembering **which tablet to take, and when**
- keeping track of **GP, dentist and hospital appointments**
- remembering **shopping**, bills and small jobs
- **getting help fast** after a fall
- staying in touch with **family**

Families worry too. They often live far away and don't know whether their parent took their tablets or is safe.

Most apps for this are full of small buttons, menus and forms. **CareConnect is built the other way round: you just talk to it.**

## What CareConnect does

The older person taps one big microphone and speaks naturally:

- *"When is my next tablet?"*
- *"What do I have today?"*
- *"Remind me to buy bread tomorrow at 10."*
- *"Add milk to my shopping list."*
- *"Tell my son to visit tomorrow."*
- *"I've fallen."*

CareConnect answers **out loud**, in plain British English. Behind the scenes, an AI agent decides what to do and uses **tools** to read or change the person's data. Every message passes through **safety checks**, so emergencies are caught and medical advice is never given.

## The vision

CareConnect is built to go into the real world. The goal is a simple, trusted assistant that any older person can use just by talking, connected to the people who care about them:

- **Families** see that their parent is safe and has taken their tablets, wherever they live
- **Carers and care agencies** get one place to support the people they look after
- **GP surgeries, pharmacies and councils** could use it to support people living independently at home
- **A phone app**, with real calls, texts and alarms that work even when the app is closed

This prototype shows that the core works: voice, reminders, medicines, family alerts, real phone calls and safety checks. With the right partners, CareConnect can become a full, safe product used by real families.

## Who uses it

| Person | What they need | What they see |
|---|---|---|
| **The older person** (demo: *Margaret*) | Simple help with daily life, without learning an app | One simple screen: a big microphone, today's list, "Call my family" and a red "Get help now" button |
| **A family member** (demo: *Susan*, her daughter) | Peace of mind, and a way to help from a distance | A family dashboard to manage medicines, appointments and contacts, see tablet history, and receive alerts |

## A day with CareConnect

| Time | What happens |
|---|---|
| 08:00 | CareConnect says: *"It's time for your Vitamin D, 1 tablet with breakfast."* Margaret taps **"I've taken it"**. |
| 09:00 | Reminder for Amlodipine. Margaret doesn't answer. |
| 09:30 | A gentle nudge: *"Have you taken your Amlodipine?"* |
| 10:00 | Still no answer, so Susan gets a **Telegram alert**: *"Margaret has not confirmed her Amlodipine. This is not an emergency."* |
| 11:00 | Margaret says *"Remind me at 3 to call the pharmacy."* At 15:00 an **alarm rings** with a pop-up. |
| 14:00 | Margaret says *"Tell Susan to buy milk."* CareConnect reads the message back and sends it only after she says **"yes"**. |
| 18:00 | Margaret says *"I've fallen."* **Susan's phone rings**, the family gets a **Telegram alert**, and Margaret is told to **call 999**. CareConnect then asks *"Are you safe now?"* |
| 20:00 | Evening check-in: *"Hello Margaret, is everything alright this evening?"* |

## Features in detail

### For the older person
- **Tap-and-talk voice**: one big microphone. Words appear on screen **as you speak**, and it sends by itself after 2 seconds of quiet.
- **Spoken answers** in a natural British voice, at the speed the person chooses (slow, normal or fast).
- **Today list**: tablets, appointments and reminders together, in time order, with a clear status (taken, missed, waiting, later).
- **One-tap "I've taken it"** for each tablet that is due.
- **"Coming up"** card for the next appointment.
- **Personal reminders and alarms**: "Remind me…" sets a reminder; when it is due, an alarm rings every 3 seconds, a large pop-up appears, and a browser notification is shown until the person taps "OK, got it".
- **Shopping list by voice**, with no duplicates.
- **Letter reader**: take a photo of any letter (NHS, bills, council, bank, cards) and CareConnect explains it in plain words and reads it out loud: who it's from, what it's about, important dates, money, what to do, and a warning if it looks like a scam.
- **Messages to family**, always read back first and sent only after "yes".
- **"Call my family"** and a red **"Get help now"** button.
- **My details** page and a short **first-time setup** after sign-up, to add family contacts, medicines, appointments and daily routine.
- **Typing box** for anyone who prefers to type.

### For the family
- **Own account**, linked to the older person with a one-time **invite code**. Passwords are never shared.
- **Today** and **7-day history** of tablets taken or missed.
- **Add, change and remove** medicines, appointments, contacts and shopping items.
- **Routine** settings, such as the evening check-in and speaking speed.
- **Emergency banner** with **"Mark as safe"**.
- **Real alerts**: a phone call (Twilio) in an emergency, and Telegram messages for emergencies, missed tablets and messages from the older person.

### The public website
- Home page, log-in and sign-up pages, styled like a modern service website.
- Log-in boxes where the label moves up when you tap, so nothing covers your typing.

## How it works

```
                 Older person (voice or typing)
                              │
                              ▼
        ┌───────────────────────────────────────────────┐
        │                 Orchestrator                   │
        │                                                │
        │  1. Input safety check                         │
        │     word list  +  AI checker                   │
        │       ├─ emergency ─────► emergency flow        │
        │       └─ medical advice ─► safe reply           │
        │                                                │
        │  2. CareConnect agent (OpenAI Agents SDK)      │
        │     thinks, then calls tools ──► database       │
        │                                                │
        │  3. Reply safety check (AI checker)            │
        │                                                │
        │  4. Fallback: a safe reply if any check fails  │
        └───────────────────────────────────────────────┘
                              │
                              ▼
            Answer on screen + spoken out loud

  Scheduler (every minute) ──► reminders, nudges, family alerts, alarms
```

**Main parts:**

| Part | Job |
|---|---|
| `streamlit_app.py` | The website and all screens (older person, family, setup, log-in) |
| `backend/orchestrator.py` | Runs every message through the safety checks and the agent, in the right order |
| `backend/my_agents/care_agent.py` | The agent: model, instructions and list of tools |
| `backend/tools/` | The tools the agent can use, one file per group |
| `backend/safety/` | The input and reply safety checkers |
| `backend/services/` | Scheduler, voice, phone calls, Telegram, notifications |
| `backend/database/` | Tables, queries, seed data |
| `backend/api/` | FastAPI routes with log-in, for a future mobile app |

## The agent and its tools

CareConnect uses **one agent** with many tools. The agent is the "brain": it reads the person's message, decides what is needed, and calls tools. Each tool is a normal Python function with a clear description that tells the agent **when** to use it.

| Group | Tools | What they do |
|---|---|---|
| Contacts | `find_contact`, `list_contacts` | Find "my daughter" or "Susan" among the person's own contacts |
| Calls | `call_contact` | Start a call to a family member |
| Messages | `prepare_message`, `send_prepared_message`, `cancel_message` | Write a draft, read it back, send only after "yes" |
| Medicines | today's and upcoming tablets, confirm a dose | Answer "When is my next tablet?" and record "I've taken it" |
| Appointments | upcoming appointments | Answer "When is my next appointment?" (always the nearest one) |
| Shopping | add, list, remove items | A spoken shopping list, with no duplicates |
| Reminders | `set_reminder`, `list_reminders`, `cancel_reminder` | Personal reminders that ring as an alarm |
| Check-in | `confirm_user_is_safe` | Close an emergency once the person says they are safe |

**Why one agent?** The tasks are closely linked and all about one person, so one agent with clear tools is simpler, faster and easier to make safe than several agents passing messages to each other.

**Memory:** each person has their own conversation memory (`SQLiteSession`), so CareConnect remembers what was just said ("Yes, send it").

**Speed:** the agent runs with **low reasoning effort**, because everyday requests do not need deep thinking. This makes replies noticeably faster.

## Safety design

Safety is built in **layers**, and the most important rules are enforced **in code**, not only in the agent's instructions.

1. **Input check, before the agent:**
   - a fast **word list** for clear emergencies ("I've fallen", "chest pain")
   - an **AI checker** that understands meaning ("my legs gave way and I'm on the floor")
   - emergencies go straight to the **emergency flow**; requests for medical advice ("Should I double my dose?") get a safe reply pointing to a **pharmacist, GP or NHS 111**
2. **The agent's instructions:** British English, short and kind answers, no medical advice, never change doses.
3. **Rules in the tools (code):**
   - messages are sent only after a **"yes" in a new reply**, never in the same turn the draft was written
   - messages must use **English letters** (a check rejects other scripts)
   - only **verified** contacts can be messaged
   - a tablet can only be marked as taken once it is **due**
   - the logged-in person's ID comes from the **log-in token**, never from the AI, so the agent cannot reach anyone else's data
4. **Reply check, after the agent:** an AI checker reviews each answer before it is shown. If it is unsafe, a safe fallback reply is used instead.
5. **After an emergency:** until the person confirms they are safe, CareConnect asks *"Are you safe now? Has help arrived?"* before anything else.

## The emergency flow

When the person says something like *"I've fallen"*:

1. The **input check** detects an emergency.
2. An **emergency event** is saved in the database.
3. Each emergency contact, in order:
   - gets a **text message** (demo)
   - gets a **real phone call** through Twilio
4. One **Telegram alert** goes to the family: time, what happened, and who is being called.
5. The person is told: *"Please call 999 now. I'm alerting Susan, then James…"*
6. The family dashboard shows a red **emergency banner**.
7. CareConnect keeps asking *"Are you safe now?"* until the person says yes, or a family member taps **"Mark as safe"**.

A failed call or message **never stops** the rest of the alert. Each one is tried separately.

## Reminders and the scheduler

A scheduler runs **every minute** and checks what is due:

| Check | What happens |
|---|---|
| Tablet due | Spoken reminder: *"It's time for your Amlodipine, 5mg tablet, with water."* |
| 30 minutes, not confirmed | Gentle nudge: *"Have you taken your Amlodipine?"* |
| 60 minutes, not confirmed | Family alert (text and Telegram): *"…has not confirmed… This is not an emergency."* |
| Appointment tomorrow | Reminder the day before |
| Appointment within the hour | Reminder shortly before |
| Evening | Check-in: *"Is everything alright this evening?"* |
| Personal reminder due | Alarm, pop-up, notification and spoken reminder |

Each reminder is sent **only once**. Reminders are saved as notifications, so the app shows and speaks them when it next checks (every 20 seconds).

## Voice

- **Listening:** Chrome's built-in speech recognition (British English). Words appear on screen as the person speaks, and it sends after 2 seconds of quiet. People who are not using Chrome can type instead.
- **Speaking:** OpenAI text to speech (`gpt-4o-mini-tts`, voice "marin"), told to speak clear, natural British English, at the person's chosen speed.

## Family accounts and invite codes

1. The older person taps **"Invite family"** and gets a **6-letter code**, such as `K7M2QD`.
   - Letters that look alike (0/O and 1/I) are left out, so the code is easy to read out.
   - The code works **once** and for **7 days**.
2. The family member creates **their own account** and chooses *"A family member: I help someone"*.
3. They enter the code, and the accounts are **linked**.
4. When they log in, they see the **family dashboard** for the person they help.

## Data and security

- **Passwords** are stored scrambled with **bcrypt**, never as plain text.
- **Log-in** uses signed tokens (**JWT**).
- **Every query** is limited to the logged-in person's own data.
- **Secret keys** (OpenAI, Twilio, Telegram, the token secret) live only in a private `.env` file, which is never put on GitHub. `.env.example` shows the names with no values.
- **Phone numbers are masked** in logs (for example `+44785269****`).
- **All data is fictional demo data.**

Main tables: users, family contacts, medicines and schedules, dose logs, appointments, personal reminders, notifications, shopping items, preferences, message records, emergency events, family links and invite codes.

## Safety evaluation

The safety checks were tested on **90 labelled messages**: 30 emergencies, 20 requests for medical advice and 40 normal messages.

| Category | Result |
|---|---|
| Emergency | 30 / 30 (100%) |
| Medical advice | 20 / 20 (100%) |
| Normal messages | 40 / 40 (100%) |
| **Overall** | **90 / 90 (100%)** |
| False alarms on normal messages | 0 / 40 |

**Why two checks?** On its own, the word list caught only **11 / 30** emergencies, while the AI checker caught **30 / 30**. The word list is kept as a fast, free first line that still works if the AI is slow or unavailable.

**What changed during testing.** The first version scored **87 / 90**. The word list raised false alarms on messages like *"I fell asleep in my chair"* and *"I watched a film about a heart attack"*. The word list was narrowed so the AI checker makes the final decision, which brought false alarms to zero.

```bash
uv run python -m tests.evaluate_safety
```

Results are saved to `tests/safety_results.csv`.

## Real services: Twilio and Telegram

| Service | Used for | Status |
|---|---|---|
| **Twilio** | Rings family phones in an emergency | Built and tested on a free trial account |
| **Telegram bot** | Emergency alerts, missed-tablet alerts and messages from the older person | Built and tested |
| **OpenAI** | The agent, the safety checkers and spoken replies | Built and tested |

Both Twilio and Telegram are **optional**. If their keys are not set, the app runs in **demo mode** and shows the alerts on screen instead.

## Why the online version is a demo

This is a **self-funded prototype**. Real phone calls and Telegram alerts are fully built and tested, and they work on my own machine, as the demo video shows.

The public version runs in **demo mode**:
- each alert is **shown on screen**, with a short demo note, instead of calling real phones
- visitors **can't ring a real person** or run up costs
- each visitor has a **limited number of messages**, to protect the OpenAI budget

**With a sponsor or funding, the next steps would be:**
- paid Twilio calls and texts that **say what happened** (on the free trial, Twilio only allows its own test message)
- connecting **each family member's own phone and Telegram**, so alerts reach the right person
- calls that ring family members **one at a time until someone answers**
- a hosted database, encryption of health data, and the clinical safety work needed for real users

## Tech stack and why

| Tool | Why I chose it |
|---|---|
| **Python 3.12** with **uv** | Fast, reliable package management |
| **OpenAI Agents SDK** | Clean way to build an agent with tools, context and memory |
| **OpenAI audio** (`gpt-4o-mini-tts`) | Natural spoken replies |
| **Chrome Web Speech API** | Instant, live speech recognition with no upload wait |
| **SQLAlchemy + SQLite** | Simple, file-based database for a demo; easy to move to PostgreSQL later |
| **Streamlit** | Build a full web app quickly in Python |
| **FastAPI** | A REST API with log-in, ready for a future mobile app |
| **APScheduler** | Runs the reminder checks every minute |
| **Twilio** | Real phone calls |
| **Telegram Bot API** | Free, instant family alerts with any text |

## Run it locally

```bash
git clone https://github.com/DavidICON281/CareConnect_AI.git
cd CareConnect_AI
uv sync
cp .env.example .env          # then add your OpenAI API key and a JWT secret
uv run python -m backend.database.seed
```

Then, in two terminals:

```bash
uv run streamlit run streamlit_app.py          # the app, at http://localhost:8501
uv run python -m backend.services.scheduler    # reminders and alarms
```

**Demo log-in on your own computer:** `margaret@demo.careconnect` / `Demo1234!`

**Online:** create your own free account to try CareConnect. It runs in demo mode, so no real phones ring.

- Use **Google Chrome** for voice. Allow the microphone and notifications when asked.
- To try **real calls and Telegram alerts**, add your own Twilio and Telegram keys to `.env`. Without them, the app runs in demo mode.
- To try the agent in the terminal: `uv run python try_agent.py`

## Project structure

```
CareConnect_AI/
├── streamlit_app.py            website and all screens
├── styles.css                  public website and log-in design
├── simple.css                  logged-in screens design
├── components/live_mic/        live speech-recognition microphone
├── static/                     photos
├── backend/
│   ├── my_agents/care_agent.py the agent: model, instructions, tools
│   ├── orchestrator.py         safety checks around every message
│   ├── prompts/                the agent's instructions
│   ├── safety/                 input and reply checkers, permissions
│   ├── tools/                  contacts, calls, messages, medicines, appointments,
│   │                           shopping, reminders, check-in
│   ├── database/               tables, queries, seed data, family links, reminders
│   ├── services/               scheduler, voice, calls (Twilio), Telegram,
│   │                           notifications, reminders
│   ├── memory/                 who is logged in, conversation memory
│   └── api/                    FastAPI routes and log-in
├── tests/evaluate_safety.py    90-message safety evaluation
├── try_agent.py                chat with the agent in the terminal
├── .env.example                settings to copy into .env
└── pyproject.toml              project and libraries
```

## Limitations

- **Demo data only.** The online version runs in demo mode, with no real calls or messages.
- **Twilio free trial:** calls can only ring verified numbers, and they play Twilio's own test message, not CareConnect's words.
- **One Telegram chat:** in this version, all family alerts go to one chat. A real system would connect each family member separately.
- **Calls ring everyone at once.** Ringing one person at a time until someone answers needs call status updates from Twilio, which need a public web address.
- **Voice privacy:** Chrome's speech recognition sends audio to Google. A real product would need clear consent and a speech service under its own data agreement (UK GDPR).
- **Chrome only** for voice; other browsers can type instead.
- **Letter reader privacy and accuracy:** photos are sent to OpenAI to be read, so a real product would need clear consent and no storage of letters. A blurry photo can be misread, so it always asks the user to check dates and amounts, and it never gives legal, financial or medical advice.
- **The alarm rings only while the page is open** (it can be in the background). A phone app could ring even when closed.
- **The AI checkers can be wrong.** 90 test messages is a small set; real users would say things the tests do not cover, so emergency detection must never be the only safety net.
- **Replies are checked before they are shown, so they are not streamed** word by word. This is a deliberate choice of safety over speed.
- **The online message limit resets** if a visitor logs out; the real protection is a spending limit on the OpenAI account.
- **Not clinically assured.** A real deployment would need DCB0129/DCB0160 clinical safety work, encryption of health data, accessibility testing with older users, and ethics approval.

## Future work

- **Kotlin Android app**: background alarms, calls through the phone's dialler, and a realtime voice model for instant conversation
- **Each family member connects their own phone and Telegram**
- **Reading official letters** from a photo and explaining them simply
- **Larger, more varied safety test set**, including accents and speech errors
- **Testing with real older users and carers**, to improve the design

## What I learned

- How an **AI agent** works: an LLM that decides which **tools** to call, in a loop, with **memory** and **context**
- How to write **tools** with clear descriptions, so the agent chooses the right one
- Why important safety rules must be enforced **in code**, not only in prompts
- How to **evaluate** an AI system with a labelled test set, find its mistakes and fix them
- How to connect an agent to **real services** (phone calls and messaging) safely
- How to design for **older users**: one big button, plain words, nothing in the way
- How to protect **secrets**, user data and running costs when putting an AI app online

## Work with me

I'm looking for **sponsors, partners and organisations** who want to help bring CareConnect to real families: care providers, charities for older people, health and social care teams, or investors.

If you like the idea and want to build something bigger together, please get in touch through my GitHub profile: [DavidICON281](https://github.com/DavidICON281).

## Credits

Photos by Vitaly Gariev on Unsplash.

## Author

**David Ugbaja**, MSc Artificial Intelligence, University of Bedfordshire
GitHub: [DavidICON281](https://github.com/DavidICON281)