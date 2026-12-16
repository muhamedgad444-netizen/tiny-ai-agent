# test_tools.py - fast offline unit tests (no Gemini API key or internet required).
# Run from the project root or backend folder:
#   python -m unittest discover -s backend -p "test_*.py" -v

import os
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

# Allow running from either project root or backend/
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import agent  # noqa: E402
import tools  # noqa: E402

with patch.object(tools, "init_db"):
    import main  # noqa: E402


class TempDbTestCase(unittest.TestCase):
    """Base test case that gives every test a fresh temporary SQLite database."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self._orig_db = tools.DB_FILE
        tools.DB_FILE = os.path.join(self._tmpdir.name, "test.db")
        tools.init_db()

    def tearDown(self):
        tools.DB_FILE = self._orig_db
        self._tmpdir.cleanup()


class TestCalculateAndTime(TempDbTestCase):
    def test_calculate_valid_and_precedence(self):
        self.assertEqual(tools.calculate("(12 + 8) * 3 ** 2")["result"], 180)
        self.assertEqual(tools.calculate("-5 + 2.5")["result"], -2.5)
        self.assertEqual(tools.calculate("10 % 3")["result"], 1)
        self.assertEqual(tools.calculate("1404 // 60")["result"], 23)

    def test_calculate_errors_and_safety(self):
        self.assertIn("error", tools.calculate("10 / 0"))
        self.assertIn("error", tools.calculate("10 // 0"))
        self.assertIn("error", tools.calculate("2 ** 101"))
        self.assertIn("error", tools.calculate("__import__('os').system('echo hi')"))
        self.assertIn("error", tools.calculate("True + 1"))

    def test_get_current_time(self):
        res = tools.get_current_time("Africa/Cairo")
        for key in ("timezone", "date", "weekday", "time", "full"):
            self.assertIn(key, res)
        self.assertEqual(res["timezone"], "Africa/Cairo")

        bad = tools.get_current_time("Mars/Olympus")
        self.assertIn("error", bad)


class TestAlarmsAndNotes(TempDbTestCase):
    def test_alarms_crud(self):
        a1 = tools.set_alarm("2026-12-15 14:30", "Tea")
        a2 = tools.set_alarm("07:30", "Morning")
        a3 = tools.set_alarm("9:5", "Padded")
        a4 = tools.set_alarm("2026-1-5 9:5", "Full Padded")
        self.assertEqual(a1["status"], "saved")
        self.assertEqual(a2["status"], "saved")
        self.assertEqual(a3["time_str"], "09:05")
        self.assertEqual(a4["time_str"], "2026-01-05 09:05")

        bad = tools.set_alarm("tomorrow at 5", "Invalid")
        self.assertIn("error", bad)

        alarms = tools.list_alarms()["alarms"]
        self.assertEqual(len(alarms), 4)

        deleted = tools.delete_alarm(a1["id"])
        self.assertEqual(deleted, {"status": "deleted", "id": a1["id"]})
        self.assertIn("error", tools.delete_alarm(9999))
        self.assertIn("error", tools.delete_alarm("abc"))

    def test_notes_crud_and_search(self):
        n1 = tools.save_note("Groceries", "milk, eggs, bread")
        n2 = tools.save_note("Python Ideas", "Practice list comprehensions")
        self.assertEqual(n1["status"], "saved")
        self.assertEqual(n2["status"], "saved")

        notes = tools.list_notes()["notes"]
        self.assertEqual([n["title"] for n in notes], ["Python Ideas", "Groceries"])

        # Case-insensitive match in content and title
        by_content = tools.search_notes("MILK")["notes"]
        self.assertEqual(len(by_content), 1)
        self.assertEqual(by_content[0]["id"], n1["id"])

        by_title = tools.search_notes("python")["notes"]
        self.assertEqual(len(by_title), 1)
        self.assertEqual(by_title[0]["id"], n2["id"])

        self.assertIn("error", tools.search_notes("   "))

        self.assertEqual(tools.delete_note(n1["id"]), {"status": "deleted", "id": n1["id"]})
        self.assertIn("error", tools.delete_note(n1["id"]))
        self.assertIn("error", tools.delete_note("not-an-int"))


class TestMessagesAndAgent(TempDbTestCase):
    def test_persistent_messages_and_sliding_window(self):
        tools.save_message("user", "u1")
        tools.save_message("model", "m1", tool_trace=[{"tool": "calculate", "args": {"expression": "1+1"}, "result": {"result": 2}}], latency_ms=12.5, hit_max_steps=False)
        tools.save_message("user", "u2")
        tools.save_message("model", "m2", hit_max_steps=True)
        tools.save_message("user", "u3")
        tools.save_message("model", "m3")

        all_msgs = tools.list_messages()
        self.assertEqual(len(all_msgs), 6)
        self.assertEqual(all_msgs[1]["tool_trace"][0]["tool"], "calculate")
        self.assertFalse(all_msgs[1]["hit_max_steps"])
        self.assertTrue(all_msgs[3]["hit_max_steps"])

        # max_turns=2 returns newest 4 messages in chronological order
        recent = tools.get_recent_history(max_turns=2)
        self.assertEqual([m["text"] for m in recent], ["u2", "m2", "u3", "m3"])

        tools.clear_messages()
        self.assertEqual(tools.list_messages(), [])

    def test_run_agent_direct_reply(self):
        fake_resp = SimpleNamespace(function_calls=None, text="Hello there!")
        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=lambda **kwargs: fake_resp)
        )
        with patch.object(agent, "get_client", return_value=fake_client):
            res = agent.run_agent("Hi", [])

        self.assertEqual(res["answer"], "Hello there!")
        self.assertEqual(res["tool_trace"], [])
        self.assertFalse(res["hit_max_steps"])

    def test_run_agent_tool_call_and_reply(self):
        call = SimpleNamespace(name="calculate", args={"expression": "6 * 7"})
        resp1 = SimpleNamespace(
            function_calls=[call],
            candidates=[SimpleNamespace(content=agent.types.Content(role="model", parts=[]))],
            text="",
        )
        resp2 = SimpleNamespace(function_calls=None, text="The answer is 42.")
        responses = iter([resp1, resp2])

        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=lambda **kwargs: next(responses))
        )
        with patch.object(agent, "get_client", return_value=fake_client):
            res = agent.run_agent("What is 6 * 7?", [])

        self.assertEqual(res["answer"], "The answer is 42.")
        self.assertFalse(res["hit_max_steps"])
        self.assertEqual(len(res["tool_trace"]), 1)
        self.assertEqual(res["tool_trace"][0]["result"], {"expression": "6 * 7", "result": 42})

    def test_run_agent_hits_max_steps(self):
        call = SimpleNamespace(name="list_notes", args={})
        loop_resp = SimpleNamespace(
            function_calls=[call],
            candidates=[SimpleNamespace(content=agent.types.Content(role="model", parts=[]))],
            text="",
        )
        fake_client = SimpleNamespace(
            models=SimpleNamespace(generate_content=lambda **kwargs: loop_resp)
        )
        with patch.object(agent, "get_client", return_value=fake_client):
            res = agent.run_agent("Loop forever", [])

        self.assertTrue(res["hit_max_steps"])
        self.assertEqual(len(res["tool_trace"]), agent.MAX_STEPS)
        self.assertIn(str(agent.MAX_STEPS), res["answer"])

    def test_main_routes(self):
        fake_result = {
            "answer": "Saved!",
            "tool_trace": [],
            "latency_ms": 10.0,
            "hit_max_steps": False,
        }
        with patch.object(main, "run_agent", return_value=fake_result):
            reply = main.chat(main.ChatRequest(message="Hi"))
        self.assertEqual(reply["answer"], "Saved!")

        note = tools.save_note("Study", "Read STUDY_GUIDE.md")
        alarm = tools.set_alarm("09:00", "Standup")

        state = main.get_state()
        self.assertEqual(len(state["messages"]), 2)
        self.assertEqual(len(state["notes"]), 1)
        self.assertEqual(len(state["alarms"]), 1)

        self.assertEqual(main.remove_note(note["id"])["status"], "deleted")
        with self.assertRaises(HTTPException) as ctx:
            main.remove_note(note["id"])
        self.assertEqual(ctx.exception.status_code, 404)

        self.assertEqual(main.remove_alarm(alarm["id"])["status"], "deleted")
        main.reset_memory()
        self.assertEqual(main.get_state()["messages"], [])


if __name__ == "__main__":
    unittest.main()
