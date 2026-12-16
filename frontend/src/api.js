// api.js - every call to the FastAPI backend lives here, one tiny function each.

const API = "http://localhost:8000";

// Small helper: call fetch, throw a readable error if the server says no
async function request(path, options) {
  const res = await fetch(API + path, options);
  let data = {};
  try {
    data = await res.json();
  } catch {
    // Non-JSON response (for example an HTML error page)
  }
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

export function sendChat(message) {
  return request("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message }),
  });
}

export function getState() {
  return request("/state");
}

export function deleteAlarm(id) {
  return request(`/alarms/${id}`, { method: "DELETE" });
}

export function deleteNote(id) {
  return request(`/notes/${id}`, { method: "DELETE" });
}

export function resetChat() {
  return request("/reset", { method: "POST" });
}
