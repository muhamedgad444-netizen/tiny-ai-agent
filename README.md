# Tiny AI Agent (Gemini native tool calling)

A small AI agent you can read top to bottom. No LangChain, no agent frameworks:
just a `for` loop, a dictionary of Python functions, and Gemini's built-in function calling.

```
ai-agent-app/
├── STUDY_GUIDE.md            # Easy-English guide + mini quiz for studying
├── backend/
│   ├── tools.py              # 9 tools + SQLite helpers (alarms, notes, messages) + TOOLS
│   ├── agent.py              # the whole agent loop (run_agent)
│   ├── main.py               # FastAPI: /chat, /state, /alarms/{id}, /notes/{id}, /reset
│   ├── eval_agent.py         # 12-prompt live test script (needs GEMINI_API_KEY)
│   ├── test_tools.py         # fast offline unit tests (no API key needed)
│   ├── requirements.txt
│   └── .env.example
└── frontend/                 # Vite + React + Tailwind (JavaScript)
    └── src/
        ├── App.jsx           # chat, banners, persistent history, starter prompts
        ├── ToolTrace.jsx     # collapsible "Agent Tool Trace" + MAX_STEPS warning
        ├── Sidebar.jsx       # live alarms & notes with delete buttons
        ├── useAlarmWatcher.js# checks alarms every 5s and plays a Web Audio alert
        └── api.js            # fetch calls to the backend
```

## 1. Run the backend

You need Python 3.11+ and a free Gemini API key from https://aistudio.google.com/apikey

```bash
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then paste your key into .env
uvicorn main:app --reload --port 8000
```

Check it: http://localhost:8000/docs shows an interactive page for every endpoint.

## 2. Run the frontend

You need Node 18+.

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

## 3. Run the tests

Fast offline unit tests (no API key required):

```bash
python -m unittest discover -s backend -p "test_*.py" -v
```

Live Gemini evaluation (12 prompts, requires `GEMINI_API_KEY` in `backend/.env`):

```bash
cd backend
python eval_agent.py
```

Example output:

```
 1. PASS  math: percent        tools=['calculate']  1204.3 ms
 4. PASS  chained alarm        tools=['get_current_time', 'set_alarm']  2310.8 ms
 9. PASS  chat: fun fact       tools=[]  980.1 ms
Accuracy: 10/10 = 100%
```

LLMs are not 100% deterministic, so an occasional FAIL is normal. Run again, or read the
tools it actually used (printed on each line) to see what it did differently.

## How the agent works

```
User message
    │
    ▼
┌─► Ask Gemini (messages + tool list)
│        │
│        ├── plain text answer ──────────► return {answer, tool_trace, latency_ms}
│        │
│        └── "please call tool X(args)"
│                 │
│                 ▼
│          Run TOOLS["X"](**args) in Python
│                 │
└──── add the result to the messages ◄─────┘        (max 5 rounds)
```

1. **Tools are plain functions.** The SDK turns each function's name, type hints and docstring
   into a description for Gemini. Better docstrings = better tool choices.
2. **Gemini never runs code.** It only replies "call `set_alarm` with these arguments".
   Our loop runs the function and sends the result back.
3. **Chaining happens by itself.** "Alarm in 25 minutes" needs the current time first, so
   Gemini asks for `get_current_time`, sees the result, then asks for `set_alarm`.
4. **Errors are data.** Tools return `{"error": "..."}` instead of raising, so the model can
   explain "division by zero" in plain words.

## Study guide

New to AI agents? Read [STUDY_GUIDE.md](./STUDY_GUIDE.md) for an easy-English walkthrough of every concept, every file, and a 10-question mini quiz.

## API reference

| Method | Path | Body | Returns |
|--------|------|------|---------|
| POST | `/chat` | `{"message": "..."}` | `{answer, tool_trace, latency_ms, hit_max_steps}` |
| GET | `/state` | - | `{alarms: [...], notes: [...], messages: [...]}` |
| DELETE | `/alarms/{id}` | - | `{status: "deleted", id}` (404 if missing) |
| DELETE | `/notes/{id}` | - | `{status: "deleted", id}` (404 if missing) |
| POST | `/reset` | - | clears saved chat history (`messages` table) |

Try it without the UI:

```bash
curl -X POST localhost:8000/chat -H "Content-Type: application/json" \
     -d '{"message": "What is 2 ** 10 + 5?"}'
```

## Safety notes

- `calculate` never uses `eval()`. It parses the text with `ast`, then walks the tree and only
  allows numbers and `+ - * / ** %`. Anything else (function calls, names, strings) is rejected.
  Exponents above 100 are blocked so `9 ** 9 ** 9` cannot freeze the server.
- The loop is capped at 5 steps, so a confused model can't run forever (and the UI shows a warning badge if the cap is reached).
- Chat history is stored in SQLite (`messages` table) with a `threading.Lock()` protecting concurrent turns; still single-user by design.

## Troubleshooting

| Problem | Fix |
|---------|-----|
| `Agent error: ... API key ...` | Check `backend/.env` has `GEMINI_API_KEY=...` and restart uvicorn |
| `429` / quota errors | Free tier is rate-limited; wait a minute (the eval script already pauses 3 s between tests) |
| Browser shows "Failed to fetch" | Backend isn't running on port 8000, or the frontend isn't on port 5173 (CORS list in `main.py`) |
| `ZoneInfoNotFoundError` on Windows | `pip install tzdata` (already in requirements.txt) |

## Ideas to extend it (each is one small change)

- Add a tool: write a function with a docstring in `tools.py`, add it to `TOOLS`. Nothing else changes.
- Add `edit_note(note_id, title, content)` to update existing notes.
- Stream replies to the UI with `generate_content_stream`.
- Support multiple users by adding a `user_id` column to the `messages`, `alarms`, and `notes` tables.
