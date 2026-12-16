# agent.py - the entire agent loop lives in this one file.
#
# The idea in one sentence:
#   Ask Gemini -> if it wants a tool, run the tool -> give the result back -> ask again.
# We repeat that until Gemini answers in plain text (or we hit the step limit).

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from tools import TOOLS

# Step 1: read GEMINI_API_KEY from backend/.env (if there is one)
ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_FILE)

MODEL = "gemini-3.5-flash-lite"
MAX_STEPS = 5   # safety limit: the agent can never loop forever

SYSTEM_PROMPT = """You are a helpful assistant with tools for math, time, alarms and notes.
Rules:
1. For math questions and calculations, never do arithmetic in your head—always use the calculate tool.
2. For relative alarms like "in 25 minutes", first call get_current_time, add the offset directly
   to get "YYYY-MM-DD HH:MM" (do NOT call calculate for this), then immediately call set_alarm.
3. If a tool returns an error, explain it to the user in plain words.
4. For normal conversation, answer directly without using any tool.
5. Keep answers short and friendly."""

# Step 2: create the Gemini client lazily on first use (so missing keys give a clear error
# and offline unit tests can import agent.py without needing a real API key).
_client = None


def get_client():
    global _client
    if _client is None:
        load_dotenv(ENV_FILE)
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "your-key-here":
            raise RuntimeError(
                "GEMINI_API_KEY is missing. Copy backend/.env.example to backend/.env and add your key."
            )
        _client = genai.Client(api_key=api_key)
    return _client

# Step 3: build the settings we send with every request
config = types.GenerateContentConfig(
    system_instruction=SYSTEM_PROMPT,
    # Passing plain Python functions: the SDK reads their names, type hints
    # and docstrings and turns them into tool descriptions for Gemini.
    tools=list(TOOLS.values()),
    # By default the SDK runs tools for us. We turn that OFF because we want
    # to write (and show) the loop ourselves.
    automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
)


def run_agent(user_message: str, history: list) -> dict:
    # Step 1: start the stopwatch so we can report latency
    start = time.time()
    tool_trace = []   # one entry per tool call: {tool, args, result}
    hit_max_steps = False

    # Step 2: rebuild the earlier conversation in the format Gemini expects.
    # history looks like [{"role": "user", "text": "..."}, {"role": "model", "text": "..."}]
    contents = []
    for turn in history:
        contents.append(
            types.Content(role=turn["role"], parts=[types.Part(text=turn["text"])])
        )

    # Step 3: add the new user message at the end
    contents.append(types.Content(role="user", parts=[types.Part(text=user_message)]))

    # Step 4: the agent loop (at most MAX_STEPS rounds)
    for step in range(MAX_STEPS):
        # Step 4a: ask Gemini, sending the full conversation so far plus the tool list
        response = get_client().models.generate_content(
            model=MODEL, contents=contents, config=config
        )

        # Step 4b: did Gemini ask us to run any tools?
        function_calls = response.function_calls

        # Step 4c: no tool calls means Gemini wrote its final answer -> we are done
        if not function_calls:
            answer = response.text or ""
            break

        # Step 4d: keep Gemini's "I want to call these tools" message in the conversation,
        # otherwise Gemini would not remember what it asked for
        contents.append(response.candidates[0].content)

        # Step 4e: run every tool Gemini asked for
        result_parts = []
        for call in function_calls:
            args = dict(call.args or {})
            function = TOOLS.get(call.name)

            if function is None:
                # Gemini named a tool that does not exist -> tell it, don't crash
                result = {"error": f"Unknown tool: {call.name}"}
            else:
                try:
                    result = function(**args)   # <- the tool actually runs here
                except Exception as e:
                    # Any unexpected crash becomes an error message the model can read
                    result = {"error": str(e)}

            # Step 4f: save this call so the UI can show it in "Agent Tool Trace"
            tool_trace.append({"tool": call.name, "args": args, "result": result})

            # Step 4g: package the result in the format Gemini expects back
            result_parts.append(
                types.Part.from_function_response(name=call.name, response={"result": result})
            )

        # Step 4h: add all results to the conversation, then loop to ask Gemini again
        contents.append(types.Content(role="user", parts=result_parts))

    else:
        # Step 5: this "else" belongs to the for loop. It runs only if we never hit "break",
        # which means Gemini was still asking for tools after MAX_STEPS rounds.
        hit_max_steps = True
        answer = f"Sorry, I stopped after {MAX_STEPS} steps without finishing. Try a simpler request."

    # Step 6: report what happened
    latency_ms = round((time.time() - start) * 1000, 1)
    return {
        "answer": answer,
        "tool_trace": tool_trace,
        "latency_ms": latency_ms,
        "hit_max_steps": hit_max_steps,
    }
