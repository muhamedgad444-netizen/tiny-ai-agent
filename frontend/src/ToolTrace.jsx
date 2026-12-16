// ToolTrace.jsx - the collapsible "Agent Tool Trace" shown above each reply.
// Each row reads:  Tool -> Args -> Result
import { useState } from "react";

export default function ToolTrace({ trace, hitMaxSteps }) {
  // open = is the list expanded? (starts collapsed to keep the chat tidy)
  const [open, setOpen] = useState(false);

  // Normal chat replies call no tools, so there is nothing to show unless we hit the limit
  const hasTrace = trace && trace.length > 0;
  if (!hasTrace && !hitMaxSteps) return null;

  return (
    <div className="mb-2.5">
      <div className="flex flex-wrap items-center gap-2">
        {hasTrace && (
          <button
            onClick={() => setOpen(!open)}
            className="trace-pill inline-flex items-center gap-2 rounded-full px-3.5 py-1.5 text-sm font-medium"
          >
            🔧 Agent Tool Trace ({trace.length} {trace.length === 1 ? "call" : "calls"}) {open ? "▲" : "▼"}
          </button>
        )}

        {hitMaxSteps && (
          <span className="trace-limit-badge inline-flex items-center rounded-full px-3.5 py-1.5 text-sm font-medium">
            ⚠️ Reached step limit (5 steps)
          </span>
        )}
      </div>

      {open && hasTrace && (
        <ol className="mt-2.5 space-y-2.5">
          {trace.map((step, i) => {
            const failed = step.result && step.result.error;
            return (
              <li key={i} className="trace-card rounded-xl p-3.5 text-sm">
                <div className="mb-1.5 flex items-center gap-2">
                  <span className="text-xs text-muted">#{i + 1}</span>
                  <span className="trace-tool-name rounded-md px-2 py-0.5 font-mono text-xs font-medium">
                    {step.tool}
                  </span>
                </div>
                <div className="break-words font-mono text-xs leading-relaxed text-secondary">
                  <span className="text-muted">→ args: </span>
                  {JSON.stringify(step.args)}
                </div>
                <div
                  className={
                    "mt-1 break-words font-mono text-xs leading-relaxed " +
                    (failed ? "trace-err" : "trace-ok")
                  }
                >
                  <span className="text-muted">→ result: </span>
                  {JSON.stringify(step.result)}
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
