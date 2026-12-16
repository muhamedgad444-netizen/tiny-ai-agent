# main.py - the web server. It only connects HTTP requests to run_agent() and tools.py.
#
# Run it with:   uvicorn main:app --reload --port 8000

import threading

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import tools
from agent import run_agent

# Step 1: create the app
app = FastAPI(title="Tiny AI Agent")

# Step 2: allow the local frontend (5173, 5174, etc.) to call this API from the browser
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_methods=["*"],
    allow_headers=["*"],
)

# Step 3: make sure the SQLite tables exist when the server starts
tools.init_db()

# Step 4: sliding-window memory backed by SQLite, protected by a lock so concurrent
# worker-thread requests do not interleave turns out of order.
# We keep the last 5 turns = 5 user messages + 5 model replies = 10 entries.
MAX_TURNS = 5
chat_lock = threading.Lock()


class ChatRequest(BaseModel):
    message: str


# NOTE: these are plain "def" (not "async def") on purpose. run_agent() waits for the
# network, and FastAPI runs plain "def" routes in a worker thread so the server stays responsive.

@app.post("/chat")
def chat(req: ChatRequest):
    # Step 1: reject empty messages
    message = req.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    # Step 2: run the agent with the remembered conversation and persist both turns
    with chat_lock:
        history = tools.get_recent_history(MAX_TURNS)
        try:
            result = run_agent(message, history)
        except Exception as e:
            # Gemini errors (bad API key, rate limit, no internet) end up here
            raise HTTPException(status_code=500, detail=f"Agent error: {e}")

        tools.save_message("user", message)
        tools.save_message(
            "model",
            result["answer"],
            result["tool_trace"],
            result["latency_ms"],
            result["hit_max_steps"],
        )

    return result


@app.get("/state")
def get_state():
    # The UI loads saved alarms, notes, and chat messages from SQLite
    return {
        "alarms": tools.list_alarms()["alarms"],
        "notes": tools.list_notes()["notes"],
        "messages": tools.list_messages(),
    }


@app.delete("/alarms/{alarm_id}")
def remove_alarm(alarm_id: int):
    result = tools.delete_alarm(alarm_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.delete("/notes/{note_id}")
def remove_note(note_id: int):
    result = tools.delete_note(note_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.post("/reset")
def reset_memory():
    # "New chat" button: forget the conversation (alarms and notes stay in the database)
    with chat_lock:
        return tools.clear_messages()
