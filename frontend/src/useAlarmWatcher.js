// useAlarmWatcher.js - checks saved alarms every 5 seconds and alerts when one is due.
import { useEffect, useRef, useState } from "react";

function pad2(n) {
  return String(n).padStart(2, "0");
}

function playBeep() {
  // Use the browser's built-in Web Audio API so we need no external sound files
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    [0, 0.25, 0.5].forEach((delay) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.value = 880;
      gain.gain.setValueAtTime(0.15, ctx.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + delay + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + delay);
      osc.stop(ctx.currentTime + delay + 0.19);
    });
  } catch {
    // Ignore if the browser blocks audio before the user clicks anything
  }
}

export function useAlarmWatcher(alarms) {
  const [ringingAlarm, setRingingAlarm] = useState(null);
  // Remember which alarms already rang this minute so they do not re-trigger every 5s
  const firedRef = useRef(new Set());

  useEffect(() => {
    function checkAlarms() {
      if (!alarms || alarms.length === 0) return;

      const now = new Date();
      const today = `${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())}`;
      const hhmm = `${pad2(now.getHours())}:${pad2(now.getMinutes())}`;
      const fullNow = `${today} ${hhmm}`;

      for (const alarm of alarms) {
        const matches = alarm.time_str === fullNow || alarm.time_str === hhmm;
        const key = `${alarm.id}:${fullNow}`;
        if (matches && !firedRef.current.has(key)) {
          firedRef.current.add(key);
          setRingingAlarm(alarm);
          playBeep();
          break;
        }
      }
    }

    checkAlarms();
    const timer = setInterval(checkAlarms, 5000);
    return () => clearInterval(timer);
  }, [alarms]);

  function dismissAlarm() {
    setRingingAlarm(null);
  }

  return { ringingAlarm, dismissAlarm };
}
