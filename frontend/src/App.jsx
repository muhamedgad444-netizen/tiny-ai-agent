// App.jsx - the whole page: chat on the left, alarms & notes on the right.
import { useEffect, useRef, useState } from "react";
import ToolTrace from "./ToolTrace.jsx";
import Sidebar from "./Sidebar.jsx";
import { sendChat, getState, deleteAlarm, deleteNote, resetChat } from "./api.js";
import { useAlarmWatcher } from "./useAlarmWatcher.js";

// The 4 clickable starter prompts shown on an empty chat
const STARTERS = [
  { label: "🧮 Math", text: "What is (125 * 8) / 5 + 2 ** 10?" },
  { label: "⏰ Chained alarm", text: "Set an alarm for 25 minutes from now called 'Tea break'" },
  { label: "📝 Note", text: "Save a note titled 'Ideas' with the content 'Build my own AI agent'" },
  { label: "💬 Normal chat", text: "Hi! Tell me a fun fact about the pyramids of Giza." },
];

export default function App() {
  // messages: [{ role: "user" | "model", text, trace, latency, hitMaxSteps, isError }]
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [errorBanner, setErrorBanner] = useState("");
  const [state, setState] = useState({ alarms: [], notes: [] });
  const [theme, setTheme] = useState(() => localStorage.getItem("tiny-agent-comfort-theme") || "warm");
  const [fontSize, setFontSize] = useState(() => Number(localStorage.getItem("tiny-agent-font-size")) || 18);
  const bottomRef = useRef(null);
  const { ringingAlarm, dismissAlarm } = useAlarmWatcher(state.alarms);

  // Keep the HTML data-theme and root font-size synced with the user's comfort settings
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("tiny-agent-comfort-theme", theme);
  }, [theme]);

  useEffect(() => {
    document.documentElement.style.fontSize = `${fontSize}px`;
    localStorage.setItem("tiny-agent-font-size", String(fontSize));
  }, [fontSize]);

  // Step 1: load saved alarms, notes, and chat history once when the page opens
  useEffect(() => {
    refreshState({ loadMessages: true });
  }, []);

  // Step 2: scroll to the newest message whenever the chat changes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function refreshState({ loadMessages = false } = {}) {
    try {
      const data = await getState();
      setState({ alarms: data.alarms || [], notes: data.notes || [] });
      if (loadMessages && Array.isArray(data.messages)) {
        setMessages(
          data.messages.map((m) => ({
            role: m.role,
            text: m.text,
            trace: m.tool_trace,
            latency: m.latency_ms,
            hitMaxSteps: m.hit_max_steps,
          }))
        );
      }
      setErrorBanner("");
    } catch (e) {
      setErrorBanner(`Backend unreachable: ${e.message}`);
    }
  }

  async function send(text) {
    const message = text.trim();
    if (!message || loading) return;

    // Step 1: show the user's message right away and clear the input box
    setMessages((prev) => [...prev, { role: "user", text: message }]);
    setInput("");
    setLoading(true);
    setErrorBanner("");

    try {
      // Step 2: ask the backend (this is where the agent loop runs)
      const data = await sendChat(message);
      setMessages((prev) => [
        ...prev,
        {
          role: "model",
          text: data.answer,
          trace: data.tool_trace,
          latency: data.latency_ms,
          hitMaxSteps: data.hit_max_steps,
        },
      ]);
    } catch (e) {
      setMessages((prev) => [...prev, { role: "model", text: e.message, isError: true }]);
    }

    // Step 3: the agent may have changed alarms or notes -> refresh the sidebar
    await refreshState();
    setLoading(false);
  }

  async function handleDeleteAlarm(id) {
    try {
      await deleteAlarm(id);
      if (ringingAlarm?.id === id) dismissAlarm();
      await refreshState();
    } catch (e) {
      setErrorBanner(`Could not delete alarm: ${e.message}`);
    }
  }

  async function handleDeleteNote(id) {
    try {
      await deleteNote(id);
      await refreshState();
    } catch (e) {
      setErrorBanner(`Could not delete note: ${e.message}`);
    }
  }

  async function handleNewChat() {
    try {
      await resetChat();
      setMessages([]);
      setErrorBanner("");
    } catch (e) {
      setErrorBanner(`Could not clear chat: ${e.message}`);
    }
  }

  return (
    <div className="app-frame mx-auto flex h-screen w-full max-w-[1440px] border-x">
      {/* ================= Left column: chat ================= */}
      <main className="flex min-w-0 flex-1 flex-col">
        <header className="panel flex flex-wrap items-center justify-between gap-3 border-b px-6 py-4">
          <div>
            <h1 className="text-xl font-bold tracking-tight">🤖 Tiny AI Agent</h1>
            <p className="text-sm text-secondary">Gemini + native tool calling · no frameworks</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="flex items-center gap-1" title="Adjust text size">
              <button
                type="button"
                disabled={fontSize <= 16}
                onClick={() => setFontSize((s) => Math.max(16, s - 2))}
                className="btn-secondary rounded-lg px-2.5 py-2 text-xs font-semibold disabled:opacity-40"
              >
                A-
              </button>
              <button
                type="button"
                disabled={fontSize >= 20}
                onClick={() => setFontSize((s) => Math.min(20, s + 2))}
                className="btn-secondary rounded-lg px-2.5 py-2 text-xs font-semibold disabled:opacity-40"
              >
                A+
              </button>
            </div>
            <button
              type="button"
              onClick={() => setTheme((t) => (t === "warm" ? "night" : "warm"))}
              className="btn-secondary rounded-lg px-3.5 py-2 text-sm font-medium"
              title="Switch between Warm Paper and Warm Night"
            >
              {theme === "warm" ? "🌙 Warm Night" : "☀️ Warm Paper"}
            </button>
            <button
              type="button"
              onClick={handleNewChat}
              className="btn-secondary rounded-lg px-3.5 py-2 text-sm font-medium"
            >
              New chat
            </button>
          </div>
        </header>

        {/* Connection / action error banner */}
        {errorBanner && (
          <div className="banner-error flex items-center justify-between px-6 py-2.5 text-sm">
            <span>{errorBanner}</span>
            <button onClick={() => setErrorBanner("")} className="ml-4 rounded px-2 py-0.5 hover:opacity-80">
              ✕
            </button>
          </div>
        )}

        {/* Live ringing alarm banner */}
        {ringingAlarm && (
          <div className="banner-alarm flex items-center justify-between px-6 py-3 text-sm">
            <div>
              <span className="font-semibold">⏰ Alarm ringing:</span> {ringingAlarm.label}{" "}
              <span className="font-mono text-xs opacity-90">({ringingAlarm.time_str})</span>
            </div>
            <div className="flex gap-2">
              <button
                onClick={dismissAlarm}
                className="btn-secondary rounded-lg px-3 py-1.5 text-xs font-medium"
              >
                Dismiss
              </button>
              <button
                onClick={() => handleDeleteAlarm(ringingAlarm.id)}
                className="rounded-lg bg-amber-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-amber-400"
              >
                Dismiss & Delete
              </button>
            </div>
          </div>
        )}

        {/* Message list (centered reading column + vertically centered welcome) */}
        <div className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col gap-5">
            {messages.length === 0 && (
              <div className="my-auto w-full text-center">
                <h2 className="text-2xl font-bold">How can I help today?</h2>
                <p className="mt-2 mb-6 text-base text-secondary">
                  Try one of these starter prompts, or type your own below:
                </p>
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                  {STARTERS.map((s) => (
                    <button
                      key={s.label}
                      onClick={() => send(s.text)}
                      className="card-interactive rounded-xl p-5 text-left"
                    >
                      <div className="text-base font-semibold">{s.label}</div>
                      <div className="mt-1.5 text-sm leading-relaxed text-secondary">{s.text}</div>
                    </button>
                  ))}
                </div>
              </div>
            )}

            {messages.map((m, i) =>
              m.role === "user" ? (
                <div key={i} className="flex justify-end">
                  <div className="bubble-user max-w-[78%] rounded-2xl rounded-br-sm px-5 py-3.5 text-base leading-relaxed">
                    {m.text}
                  </div>
                </div>
              ) : (
                <div key={i} className="flex justify-start">
                  <div className="max-w-[85%]">
                    <ToolTrace trace={m.trace} hitMaxSteps={m.hitMaxSteps} />
                    <div
                      className={
                        "whitespace-pre-wrap rounded-2xl rounded-bl-sm px-5 py-3.5 text-base leading-relaxed " +
                        (m.isError ? "bubble-error" : "bubble-agent")
                      }
                    >
                      {m.text}
                    </div>
                    {m.latency && (
                      <div className="mt-1.5 text-xs text-muted">{m.latency} ms</div>
                    )}
                  </div>
                </div>
              )
            )}

            {loading && <div className="text-sm text-secondary">Agent is thinking…</div>}
            <div ref={bottomRef} />
          </div>
        </div>

        {/* Input box */}
        <div className="panel border-t px-6 py-4">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send(input);
            }}
            className="mx-auto flex w-full max-w-3xl gap-3"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask me to calculate, set alarms, save notes…"
              className="chat-input flex-1 rounded-xl px-5 py-3.5 text-base outline-none"
            />
            <button
              type="submit"
              disabled={loading || !input.trim()}
              className="btn-primary rounded-xl px-6 py-3.5 text-base font-medium disabled:opacity-45"
            >
              Send
            </button>
          </form>
        </div>
      </main>

      {/* ================= Right column: alarms & notes ================= */}
      <Sidebar
        alarms={state.alarms}
        notes={state.notes}
        onDeleteAlarm={handleDeleteAlarm}
        onDeleteNote={handleDeleteNote}
        ringingAlarmId={ringingAlarm?.id}
      />
    </div>
  );
}
