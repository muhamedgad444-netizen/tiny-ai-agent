# Tiny AI Agent — Easy English Study Guide

Welcome! This guide explains how the whole **Tiny AI Agent** app works in simple, clear English.
Take your time, read one section at a time, and test yourself with the mini quiz at the end.

---

## 1. What Is This App? (The Simple Story)

Normally, an AI chatbot can only **talk**. It cannot check the clock on your computer, do exact math without mistakes, or save your notes and alarms.

This app gives Gemini **9 small Python tools** so it can actually *do things* for you:
- Do safe math (`calculate`)
- Check the real time (`get_current_time`)
- Save, list, and delete alarms (`set_alarm`, `list_alarms`, `delete_alarm`)
- Save, list, search, and delete notes (`save_note`, `list_notes`, `search_notes`, `delete_note`)

And because everything is written in plain Python and React (no big agent frameworks), you can read every line and understand how AI agents really work under the hood.

---

## 2. The Big Picture

Think of the app like a restaurant:
- **You (the Browser / React)** sit at the table and place an order.
- **The Waiter (`main.py` / FastAPI)** takes your order to the kitchen, saves receipts in the notebook, and brings back the answer.
- **The Chef (`agent.py` + Gemini)** reads your order, decides if it needs any kitchen tools, and writes the final reply.
- **The Kitchen Tools (`tools.py`)** do the real work (math, clock, saving alarms and notes).
- **The Notebook (`agent.db` / SQLite)** remembers your alarms, notes, and chat messages even if you refresh the page.

```
┌───────────────────────────┐         HTTP (fetch)         ┌───────────────────────────┐
│   Frontend (React UI)     │ ───────────────────────────► │   Backend (FastAPI)       │
│   http://localhost:5173   │                              │   http://localhost:8000   │
│                           │ ◄─────────────────────────── │                           │
│ • Chat box + starter cards│     JSON answer + trace      │ • main.py (routes + lock) │
│ • ToolTrace (what ran)    │                              │ • agent.py (the loop)     │
│ • Sidebar (alarms/notes)  │                              │ • tools.py (9 tools + DB) │
│ • Alarm bell watcher      │                              └─────────────┬─────────────┘
└───────────────────────────┘                                            │
                                                           ┌─────────────┴─────────────┐
                                                           ▼                           ▼
                                                 ┌──────────────────┐        ┌──────────────────┐
                                                 │  SQLite Database │        │    Gemini API    │
                                                 │    (agent.db)    │        │ gemini-3.5-flash-lite │
                                                 └──────────────────┘        └──────────────────┘
```

---

## 3. Seven Key Ideas You Need to Know

### Idea 1: Tools Are Just Normal Python Functions
In `backend/tools.py`, each tool is a normal Python function with:
1. **Type hints** (like `expression: str` or `alarm_id: int`)
2. **A docstring** (the `"""..."""` text right under `def`)
3. **A `dict` return value** (like `{"result": 42}` or `{"error": "..."}`)

When we pass `list(TOOLS.values())` to the Gemini SDK, the SDK reads the function names, argument types, and docstrings, and teaches Gemini what each tool does.
> **Good rule:** Clear docstrings help Gemini pick the right tool!

### Idea 2: Gemini Never Runs Your Code
Gemini is just a brain that outputs text or structured requests. It **cannot** touch your files or database directly.
Instead:
1. Gemini replies: *"Please call `set_alarm` with `time_str='2026-12-15 14:30'` and `label='Tea'`."*
2. Your Python code in `agent.py` looks up `TOOLS["set_alarm"]` and runs it locally.
3. Your Python code sends the result (`{"status": "saved", ...}`) back to Gemini.
4. Gemini reads that result and writes a friendly message for you.

### Idea 3: The Agent Loop (`for step in range(MAX_STEPS)`)
An "agent" is simply a **loop** around the AI model:
1. Send the chat history + user message + tool list to Gemini.
2. Did Gemini ask to call any tools?
   - **No:** Gemini gave a plain text answer. Break out of the loop and return it!
   - **Yes:** Run each requested tool, attach the results to the conversation, and **loop back to step 1**.

Notice why we also keep `response.candidates[0].content` in `contents`: Gemini needs to see *both* its own tool request and your tool result so the conversation makes sense.

### Idea 4: Tool Chaining Happens Automatically
If you ask: **"Set an alarm for 25 minutes from now called Tea"**, Gemini realizes it does not know what time "now" is.
- **Round 1:** Gemini calls `get_current_time()`.
- **Round 2:** Gemini sees `"time": "14:05"`, adds 25 minutes (`14:30`), and calls `set_alarm("2026-12-15 14:30", "Tea")`.
- **Round 3:** Gemini sees `"status": "saved"` and replies: *"Done! I set an alarm for 14:30 called Tea."*

We didn't hardcode that 2-step sequence! Gemini figured it out because we gave it both tools and a clear system prompt.

### Idea 5: Two Important Safety Limits
1. **`MAX_STEPS = 5` (Loop Limit):** If Gemini gets confused and keeps asking for tools forever, the `for` loop stops after 5 rounds, sets `hit_max_steps = True`, and the UI shows a red warning badge: `⚠️ Reached step limit (5 steps)`.
2. **Safe Math Without `eval()`:** Python's built-in `eval()` is dangerous because someone could pass code that deletes files. Instead, `calculate()` uses `ast.parse()` to turn the math string into a tree, and `eval_node()` only allows numbers and `+ - * / ** %`. It also blocks exponents bigger than `100` so `9 ** 9 ** 9` cannot freeze the computer.

### Idea 6: Persistent Memory + Thread Lock
- **SQLite (`messages` table):** Every user message and model reply (along with its `tool_trace`, `latency_ms`, and `hit_max_steps`) is saved in `agent.db`. When you refresh the browser, `GET /state` loads the saved messages right back!
- **Sliding Window (`MAX_TURNS = 5`):** When calling Gemini, `get_recent_history(5)` only sends the **last 5 turns** (10 messages: 5 user + 5 model). That keeps requests fast and cheap while your older messages stay visible in the UI.
- **Thread Lock (`chat_lock`):** FastAPI runs normal `def` routes in worker threads. `with chat_lock:` ensures two `/chat` requests don't read or write chat history at the exact same time and mix up the order.

### Idea 7: Live Alarm Alerts in the Browser
Saving an alarm in SQLite only stores text in a database. To make it actually ring:
- `useAlarmWatcher.js` checks your saved alarms **every 5 seconds**.
- It compares each alarm's `time_str` against your computer's local clock (`YYYY-MM-DD HH:MM` or daily `HH:MM`).
- When a match happens, it pops up an amber banner at the top of the screen (**Dismiss** or **Dismiss & Delete**) and plays 3 gentle beeps using the browser's built-in **Web Audio API** (no `.mp3` file needed!).

---

## 4. File-by-File Guide

### Backend (`backend/`)
| File | What it does in plain English |
|------|-------------------------------|
| `tools.py` | Connects to SQLite (`agent.db`), creates the `alarms`, `notes`, and `messages` tables, defines all **9 tools** + chat history helpers, and lists the tools in `TOOLS`. |
| `agent.py` | Holds the `SYSTEM_PROMPT`, creates the Gemini client safely (`get_client()`), and runs the 5-step `run_agent()` loop. |
| `main.py` | The FastAPI web server. Exposes `POST /chat`, `GET /state`, `DELETE /alarms/{id}`, `DELETE /notes/{id}`, and `POST /reset`, plus CORS so port `5173` can talk to port `8000`. |
| `eval_agent.py` | Sends 12 real prompts to Gemini using a clean throw-away `eval.db` and scores how often the agent calls the right tools. |
| `test_tools.py` | Fast offline unit tests (`unittest`) that test math safety, alarms, notes, persistent messages, the agent loop (with a fake Gemini client), and FastAPI routes—without needing an API key. |

### Frontend (`frontend/src/`)
| File | What it does in plain English |
|------|-------------------------------|
| `api.js` | Small helper functions (`sendChat`, `getState`, `deleteAlarm`, `deleteNote`, `resetChat`) that call the backend with `fetch()`. |
| `App.jsx` | The main page: loads saved state on startup, shows starter buttons, sends messages, displays error/alarm banners, and holds the input box. |
| `ToolTrace.jsx` | The collapsible yellow pill (`🔧 Agent Tool Trace`) above agent replies, plus the `⚠️ Reached step limit` warning badge if `hitMaxSteps` is true. |
| `Sidebar.jsx` | The right column showing live alarms and notes, with `✕` delete buttons and an amber highlight when an alarm is ringing. |
| `useAlarmWatcher.js` | Custom React hook that checks alarms every 5 seconds and plays a Web Audio beep when an alarm time arrives. |

---

## 5. Follow One Real Request Step by Step

Suppose you type: **"Search my notes for milk"** and press **Send**:

1. **`App.jsx`** puts your message on screen, shows `"Agent is thinking…"`, and calls `sendChat("Search my notes for milk")`.
2. **`api.js`** sends a `POST http://localhost:8000/chat` request with JSON `{"message": "Search my notes for milk"}`.
3. **`main.py`** locks `chat_lock`, reads the last 5 conversation turns from SQLite via `tools.get_recent_history(5)`, and calls `run_agent(...)`.
4. **`agent.py`** sends your message + history + the 9 tool descriptions to Gemini (`gemini-3.5-flash-lite`).
5. **Gemini** replies with a function call: `search_notes(keyword="milk")`.
6. **`agent.py`** finds `TOOLS["search_notes"]`, runs it, and gets `{"keyword": "milk", "notes": [{"id": 1, "title": "Groceries", "content": "milk, eggs, bread"}]}`. It saves this in `tool_trace` and sends the result back to Gemini.
7. **Gemini** sees the note and writes a final text reply: *"I found 1 note: Groceries (milk, eggs, bread)."*
8. **`main.py`** saves both your message and Gemini's reply (with `tool_trace` and `latency_ms`) into SQLite's `messages` table, then returns the JSON response.
9. **`App.jsx`** displays the reply with a collapsible `🔧 Agent Tool Trace (1 call)` pill, then calls `refreshState()` to keep the sidebar fresh.

---

## 6. Mini Quiz (Test Yourself!)

Try answering each question in your head before clicking to open the answer.

**1. Does Gemini execute Python functions directly on your computer?**
<details>
<summary>Show answer</summary>
No! Gemini only replies with the name and arguments of the tool it wants to call. Your Python code in `agent.py` actually runs the function and sends the result back.
</details>

**2. Why does `tools.py` return `{"error": "..."}` instead of crashing with `raise`?**
<details>
<summary>Show answer</summary>
Because errors are returned to Gemini as data! When Gemini reads `{"error": "Division by zero is not allowed"}`, it can explain the problem to the user in friendly plain words.
</details>

**3. Why is `eval()` avoided in `calculate()`?**
<details>
<summary>Show answer</summary>
`eval()` runs any Python code (even dangerous commands). Instead, `calculate()` parses the text into an Abstract Syntax Tree (`ast.parse`) and only allows numbers and basic math operators (`+ - * / ** %`).
</details>

**4. What happens if Gemini keeps asking for tools more than 5 times in one request?**
<details>
<summary>Show answer</summary>
The `for step in range(MAX_STEPS)` loop finishes without `break`, triggers its `else:` block, sets `hit_max_steps = True`, and returns a safe stop message so the server never loops forever.
</details>

**5. Why did we set `automatic_function_calling` to `disable=True` in `agent.py`?**
<details>
<summary>Show answer</summary>
So we can run the loop ourselves! Writing the loop manually lets us record every step into `tool_trace` and show it in the UI.
</details>

**6. If you have 30 messages in SQLite, how many does Gemini see on the next turn?**
<details>
<summary>Show answer</summary>
Only the last 5 turns (10 messages: 5 user + 5 model) thanks to `get_recent_history(MAX_TURNS)`. All 30 stay in the database for your UI history, though.
</details>

**7. Why does `main.py` use `chat_lock = threading.Lock()`?**
<details>
<summary>Show answer</summary>
Because FastAPI runs plain `def` routes in worker threads. The lock makes sure two requests cannot read/write conversation turns at the same time and mix them up.
</details>

**8. What does `useAlarmWatcher.js` use `firedRef` (a `Set`) for?**
<details>
<summary>Show answer</summary>
It checks alarms every 5 seconds. Without `firedRef`, an alarm set for `14:30` would ring 12 times during that single minute! Recording `"id:YYYY-MM-DD HH:MM"` makes it ring only once per minute.
</details>

**9. What happens when you click "New chat" (`POST /reset`)? Are your alarms and notes deleted too?**
<details>
<summary>Show answer</summary>
No! `clear_messages()` only clears the `messages` table. Your `alarms` and `notes` tables stay safely in SQLite.
</details>

**10. What is the difference between `eval_agent.py` and `test_tools.py`?**
<details>
<summary>Show answer</summary>
`eval_agent.py` calls the real Gemini API (needs an API key and internet) to check if the LLM picks the right tools. `test_tools.py` runs 100% offline using a temporary DB and a fake Gemini client to verify your Python logic quickly.
</details>

---

## 7. Three Easy Practice Exercises

Once you feel comfortable with the code, try building one of these small upgrades yourself:

1. **Add an `edit_note` tool**
   - *Where:* `backend/tools.py`
   - *Hint:* Write `def edit_note(note_id: int, title: str, content: str) -> dict:` using SQL `UPDATE notes SET title = ?, content = ? WHERE id = ?`, then add `"edit_note": edit_note` to `TOOLS`.
2. **Add a search box in the Notes sidebar**
   - *Where:* `frontend/src/Sidebar.jsx`
   - *Hint:* Add a small `useState("")` filter input above the notes list and filter `notes` with `.filter(...)` before `.map(...)`.
3. **Add a `days_until(date_str)` tool**
   - *Where:* `backend/tools.py`
   - *Hint:* Parse `"YYYY-MM-DD"` with `datetime.strptime`, subtract today's date, and return `{"days": ...}`.
