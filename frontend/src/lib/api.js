// import.meta.env is filled in by Vite; it does not exist when the tests run in Node.
const API_URL = (import.meta.env?.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");

let memoryId;

// One random id per browser, so each visitor sees only their own documents.
export function getSessionId() {
  if (memoryId) return memoryId;
  try {
    memoryId = localStorage.getItem("session-id") || crypto.randomUUID();
    localStorage.setItem("session-id", memoryId);
  } catch {
    memoryId = crypto.randomUUID();
  }
  return memoryId;
}

export function errorMessage(status, body) {
  if (typeof body?.detail === "string") return body.detail;
  return `Request failed (${status}).`;
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: { ...options.headers, "X-Session-Id": getSessionId() },
    });
  } catch {
    throw new Error("Cannot reach the server. Please try again.");
  }
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(errorMessage(response.status, body));
  return body;
}

export const api = {
  listDocuments: () => request("/api/documents"),
  uploadDocument: (file) => {
    const form = new FormData();
    form.append("file", file);
    return request("/api/documents", { method: "POST", body: form });
  },
  deleteDocument: (id) => request(`/api/documents/${id}`, { method: "DELETE" }),
  documentUrl: (id) => request(`/api/documents/${id}/url`),
  history: () => request("/api/chat/history"),
  ask: (question, documentIds) =>
    request("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        document_ids: documentIds.length ? documentIds : null,
      }),
    }),
};
