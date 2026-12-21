# Intelligent Certification Exam Enquiry, Voucher Assistance & Exam Booking Agent

An AI-powered certification exam assistant built with **Python**, **LangChain**, **OpenAI GPT**, **Streamlit**, and **SQLite**. It understands natural-language student queries, invokes specialized Python tools, remembers session context, and enforces **human-in-the-loop confirmation** before creating, rescheduling, or cancelling simulated exam bookings.

> **Demonstration Disclaimer:** All certification fees, voucher codes, schedule slots, and bookings in this project use local demonstration data in SQLite. Never treat simulated bookings or sample fees as live certification provider records.

---

## 1. Project Folder Structure

```text
certification-exam-assistant/
├── app.py                    # Streamlit chatbot interface & confirmation cards
├── agent.py                  # LangChain tool-calling agent (create_agent + ChatOpenAI)
├── tools.py                  # 6 reusable tools + input validation + LangChain wrappers
├── certification_data.py     # Demonstration certifications, vouchers, and simulated slots
├── database.py               # SQLite schema, initialization, and CRUD helpers
├── memory.py                 # Chat history + structured session context memory
├── config.py                 # Environment configuration (.env loader)
├── requirements.txt          # Python dependencies
├── .env.example              # Environment variable template
├── README.md                 # Documentation, college report & viva guide
├── tests/
│   ├── conftest.py           # Pytest path setup
│   ├── test_tools.py         # Unit tests for all 6 tools and edge cases
│   ├── test_e2e_chat.py      # Multi-turn end-to-end LangChain agent conversation test
│   └── test_app.py           # Streamlit UI smoke test
└── screenshots/              # Folder for demonstration screenshots
```

---

## 2. Installation & Execution (Windows 11 PowerShell)

### Prerequisites
- **Python 3.12** (installed and available via `.venv`)
- An **OpenAI API Key** (for live LLM chat in Streamlit)

### Setup Steps
Open PowerShell inside `certification-exam-assistant`:

```powershell
cd d:\Akshat\Programs\CBA\agenticAI\certification-exam-assistant
```

1. **Create and activate the virtual environment** (already created if `.venv` exists):

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. **Install dependencies:**

```powershell
pip install -r requirements.txt
```

3. **Configure environment variables:**

```powershell
Copy-Item .env.example .env
notepad .env
```

Set your API key and desired OpenAI model in `.env`:

```env
OPENAI_API_KEY=sk-your-actual-key-here
OPENAI_MODEL=gpt-4o-mini
OPENAI_TEMPERATURE=0.2
DB_PATH=certification_assistant.db
```

4. **Run the automated test suite:**

```powershell
.\.venv\Scripts\python.exe -m pytest tests -v
```

5. **Run the Streamlit chatbot application:**

```powershell
.\.venv\Scripts\streamlit.exe run app.py
```

---

## 3. System Architecture

1. **User Interface Layer (`app.py`)**: Streamlit web chat with quick-action buttons, welcome guide, structured booking confirmation card, sidebar session memory viewer, and conversation reset.
2. **Agent & Memory Layer (`agent.py`, `memory.py`, `config.py`)**: Uses LangChain's `create_agent` with `ChatOpenAI` to decide when to invoke tools, maintains chat history, and tracks structured session attributes (`student_id`, `selected_certification`, `exam_code`, `preferred_date`, `examination_mode`, `voucher_code`, `voucher_status`, `booking_id`).
3. **Tool & Validation Layer (`tools.py`)**: Six pure Python functions wrapped as LangChain `StructuredTool`s. Validates dates, times, modes, voucher eligibility/expiry/redemption, slot availability, duplicate bookings, and confirmation flags.
4. **Persistence Layer (`database.py`, `certification_data.py`)**: SQLite database (`certifications`, `vouchers`, `exam_slots`, `bookings`) seeded idempotently on startup, cleanly isolated for future migration to MySQL or PostgreSQL.

---

## 4. Workflow Explanation

1. **Student sends a query** (e.g., *"I want to take the AWS Solutions Architect Associate certification."*).
2. **Intent & Tool Selection**: The LangChain agent reads the prompt + Known Session Context and calls `lookup_certification_code`.
3. **Context Retention**: `ConversationMemory` captures `exam_code = "SAA-C03"` from the tool output so subsequent turns do not re-ask the exam code.
4. **Fee, Voucher & Slot Checks**: The agent invokes `get_exam_details_and_fee`, `assist_with_voucher`, and `check_exam_schedule_availability` as needed.
5. **Human-in-the-Loop Booking**:
   - First, `book_certification_exam(..., confirmed=False)` validates inputs, checks duplicate bookings, checks voucher eligibility, rechecks slot availability, and returns `CONFIRMATION_REQUIRED` with a summary.
   - Only after the student explicitly confirms (`Confirm` in chat or clicking **Confirm Simulated Request**) does the agent call `book_certification_exam(..., confirmed=True)` to persist the simulated booking and generate a `DEMO-BK-...` ID.
6. **Reschedule / Cancel**: `manage_exam_booking` follows the same two-step confirmation pattern.

---

## 5. Description of the Six Tools

| # | Tool Function | Purpose | Key Safety / Validation Rules |
|---|---|---|---|
| 1 | `lookup_certification_code` | Maps certification name/keyword to provider, exam code, and level | Handles blank/unknown names; lists available sample certifications |
| 2 | `get_exam_details_and_fee` | Retrieves name, code, demo fee, currency, duration, format, passing reference | Explicitly labels fees as demonstration sample data |
| 3 | `assist_with_voucher` | Lists sample vouchers or validates code, expiry, exam eligibility, and redemption | Rejects unknown, expired (`EXPIRED-DEMO`), redeemed (`USED-DEMO`), and ineligible vouchers |
| 4 | `check_exam_schedule_availability` | Queries simulated slots by exam code, date, and mode (`Online` / `Test Centre`) | Normalizes dates/modes; distinguishes available vs. full (`0` seats) simulated slots |
| 5 | `book_certification_exam` | Validates student ID, duplicate booking, voucher, slot; creates demo booking | Enforces `confirmed=False` summary step before `confirmed=True` booking creation |
| 6 | `manage_exam_booking` | Reschedules or cancels an existing `DEMO-BK-...` booking | Enforces confirmation; blocks edits to cancelled bookings and unavailable target slots |

### Sample Demonstration Records
- **Certifications**: `SAA-C03` (AWS Solutions Architect Associate), `CLF-C02` (AWS Cloud Practitioner), `AZ-104` (Azure Administrator Associate), `AZ-900` (Azure Fundamentals), `ACE` (Google Cloud Associate Cloud Engineer), `SY0-701` (CompTIA Security+).
- **Sample Vouchers**:
  - `AWS50-DEMO` (Valid 50% off `SAA-C03`, `CLF-C02`)
  - `CLOUD100-DEMO` (Valid 100% off all listed sample exams)
  - `AZURE25-DEMO` (Valid 25% off `AZ-104`, `AZ-900`)
  - `EXPIRED-DEMO` (Expired test voucher)
  - `USED-DEMO` (Already-redeemed test voucher)
- **Sample Dates**: `2026-12-22`, `2026-12-23`, `2026-12-24`, `2026-12-28`, plus a 7-day window from today.

---

## 6. College Project Report Summary

- **Title**: Intelligent Certification Exam Enquiry, Voucher Assistance & Exam Booking Agent
- **Problem Statement**: Students preparing for industry certifications often struggle to locate exact exam codes, interpret fee/format details, verify voucher eligibility, and navigate multi-step exam scheduling without errors.
- **Proposed Solution**: A conversational AI agent powered by LangChain tool calling and SQLite that automates lookup, validation, and simulated scheduling while preserving human-in-the-loop approval for state-changing actions.
- **Key Features**:
  - Natural-language intent understanding and multi-tool orchestration
  - Session memory avoiding repetitive questions
  - Input validation, duplicate booking prevention, and strict separation of simulated vs. real provider data
- **Future Enhancements**: Official Pearson VUE / PSI / AWS partner API integration, ChromaDB RAG over PDF exam blueprints, and PostgreSQL multi-user deployment.

---

## 7. Viva Questions & Answers

1. **What is the difference between a standard chatbot and an Agentic AI system?**
   - A standard chatbot only generates text replies from prompt context. An Agentic AI system reasons over user intent, decides which external tools/functions to call with structured arguments, inspects tool outputs, and executes multi-step workflows.
2. **How does LangChain tool calling work in this project?**
   - Each Python function in `tools.py` is wrapped with a `StructuredTool` and Pydantic schema. In `agent.py`, `create_agent` binds these tools to `ChatOpenAI`, allowing the model to emit structured tool calls that the agent loop executes automatically.
3. **Why do we use `confirmed=False` before `confirmed=True` in booking and rescheduling?**
   - That implements **Human-in-the-Loop (HITL)** safety: the student reviews the exact booking/change summary first and must explicitly approve before the database is modified.
4. **How does the assistant remember student details across messages?**
   - `memory.py` stores both the chat transcript (`messages`) and a structured `SessionContext` (`student_id`, `exam_code`, `preferred_date`, `voucher_code`, `booking_id`), which is updated from tool results and passed into the agent's context on every turn.
5. **How are API keys protected?**
   - Secrets are loaded from `.env` using `python-dotenv` in `config.py` and never hardcoded in source files; `.env.example` provides a safe template.
6. **Can this SQLite database scale to MySQL or PostgreSQL?**
   - Yes. All SQL queries and connection handling are isolated inside `database.py`, so switching drivers (e.g., `psycopg` or SQLAlchemy) requires editing only `database.py` and `config.py`.
