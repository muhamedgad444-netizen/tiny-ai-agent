# eval_agent.py - a tiny test script: send 10 prompts to the real agent and check
# (1) did it call the right tools, in the right order?  (2) does the answer look right?
#
# Run it from the backend folder:   python eval_agent.py
# It uses its own database (eval.db) so your real alarms and notes are untouched.

import os
import time

import tools

# Step 1: start with a clean throw-away database BEFORE running anything
tools.DB_FILE = "eval.db"
if os.path.exists(tools.DB_FILE):
    os.remove(tools.DB_FILE)
tools.init_db()

from agent import run_agent  # noqa: E402  (imported after DB setup on purpose)

# Step 2: the test cases.
#   prompt          : what we send
#   tools           : tools we expect, in order ([] means "must call NO tools")
#   answer_contains : words that must appear in the answer (case-insensitive; any one is enough)
TESTS = [
    {"name": "math: percent",       "prompt": "What is 15% of 2480?",
     "tools": ["calculate"],        "answer_contains": ["372"]},
    {"name": "math: precedence",    "prompt": "Calculate (12 + 8) * 3 ** 2",
     "tools": ["calculate"],        "answer_contains": ["180"]},
    {"name": "time lookup",         "prompt": "What time is it in Cairo right now?",
     "tools": ["get_current_time"], "answer_contains": []},
    {"name": "chained alarm",       "prompt": "Set an alarm for 25 minutes from now called 'Tea'",
     "tools": ["get_current_time", "set_alarm"], "answer_contains": []},
    {"name": "list alarms",         "prompt": "Show me all my alarms",
     "tools": ["list_alarms"],      "answer_contains": ["tea"]},
    {"name": "save note",           "prompt": "Save a note titled 'Groceries' with: milk, eggs, bread",
     "tools": ["save_note"],        "answer_contains": []},
    {"name": "list notes",          "prompt": "What notes do I have?",
     "tools": ["list_notes"],       "answer_contains": ["groceries"]},
    {"name": "search notes",        "prompt": "Search my notes for milk",
     "tools": ["search_notes"],     "answer_contains": ["groceries"]},
    {"name": "delete note",         "prompt": "Delete the Groceries note",
     "tools": ["delete_note"],      "answer_contains": ["deleted", "removed", "groceries"]},
    {"name": "division by zero",    "prompt": "What is 10 / 0?",
     "tools": ["calculate"],        "answer_contains": ["zero", "undefined", "cannot", "can't", "not allowed"]},
    {"name": "chat: fun fact",      "prompt": "Tell me a fun fact about the pyramids of Giza.",
     "tools": [],                   "answer_contains": []},
    {"name": "chat: who are you",   "prompt": "Hi! Who are you and what can you help with?",
     "tools": [],                   "answer_contains": []},
]


def tools_match(expected, used):
    # No tools expected -> the agent must not have used any
    if expected == []:
        return used == []
    # Otherwise the expected tools must appear in order (extra calls in between are OK)
    position = 0
    for name in used:
        if position < len(expected) and name == expected[position]:
            position += 1
    return position == len(expected)


def answer_ok(needed_words, answer):
    if not needed_words:
        return True
    return any(word.lower() in answer.lower() for word in needed_words)


def main():
    passed = 0

    for number, test in enumerate(TESTS, start=1):
        # Step 3: every test starts with empty memory, so tests don't affect each other
        try:
            result = run_agent(test["prompt"], [])
            used = [step["tool"] for step in result["tool_trace"]]
            ok = tools_match(test["tools"], used) and answer_ok(test["answer_contains"], result["answer"])
            detail = f"tools={used}  {result['latency_ms']} ms"
        except Exception as e:
            ok, detail = False, f"ERROR: {e}"

        passed += ok
        print(f"{number:2}. {'PASS' if ok else 'FAIL'}  {test['name']:<20} {detail}")

        # Be gentle with the free-tier rate limit (about 10 requests per minute)
        time.sleep(3)

    # Step 4: final score
    print(f"\nAccuracy: {passed}/{len(TESTS)} = {passed / len(TESTS):.0%}")


if __name__ == "__main__":
    main()
