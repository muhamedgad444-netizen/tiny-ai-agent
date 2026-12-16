// Sidebar.jsx - the right column: live alarms and notes.
// It has no state of its own. App.jsx passes the data in and refreshes it.

export default function Sidebar({ alarms, notes, onDeleteAlarm, onDeleteNote, ringingAlarmId }) {
  return (
    <aside className="panel flex w-80 shrink-0 flex-col gap-7 overflow-y-auto border-l p-5 lg:w-96">
      {/* ---------- Alarms ---------- */}
      <section>
        <h2 className="mb-3 text-base font-semibold">⏰ Alarms ({alarms.length})</h2>
        {alarms.length === 0 && <p className="text-sm text-muted">No alarms yet.</p>}
        <ul className="space-y-2.5">
          {alarms.map((a) => {
            const isRinging = a.id === ringingAlarmId;
            return (
              <li
                key={a.id}
                className={
                  "flex items-center justify-between rounded-xl p-3.5 " +
                  (isRinging ? "alarm-ringing-card" : "card")
                }
              >
                <div>
                  <div className="text-base font-medium">{a.label}</div>
                  <div className="mt-0.5 font-mono text-xs text-secondary">
                    #{a.id} · {a.time_str}
                  </div>
                </div>
                <button
                  onClick={() => onDeleteAlarm(a.id)}
                  className="btn-danger-ghost rounded-lg px-2.5 py-1 text-sm"
                  title="Delete alarm"
                >
                  ✕
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      {/* ---------- Notes ---------- */}
      <section>
        <h2 className="mb-3 text-base font-semibold">📝 Notes ({notes.length})</h2>
        {notes.length === 0 && <p className="text-sm text-muted">No notes yet.</p>}
        <ul className="space-y-2.5">
          {notes.map((n) => (
            <li key={n.id} className="card rounded-xl p-3.5">
              <div className="flex items-start justify-between gap-2">
                <div className="text-base font-medium">{n.title}</div>
                <button
                  onClick={() => onDeleteNote(n.id)}
                  className="btn-danger-ghost rounded-lg px-2.5 py-0.5 text-sm"
                  title="Delete note"
                >
                  ✕
                </button>
              </div>
              <div className="mt-1.5 whitespace-pre-wrap text-sm leading-relaxed text-secondary">
                {n.content}
              </div>
              <div className="mt-2 font-mono text-xs text-muted">
                #{n.id} · {n.created_at}
              </div>
            </li>
          ))}
        </ul>
      </section>
    </aside>
  );
}
