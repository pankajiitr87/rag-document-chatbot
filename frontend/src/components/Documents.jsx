import { useState } from "react";
import { api } from "../lib/api.js";

export default function Documents({ documents, selected, setSelected, refresh, loadError }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function upload(event) {
    const input = event.target;
    const file = input.files[0];
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      await api.uploadDocument(file);
      await refresh();
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
      input.value = "";
    }
  }

  async function remove(doc) {
    if (!window.confirm(`Delete ${doc.filename}?`)) return;
    try {
      await api.deleteDocument(doc.id);
      await refresh();
    } catch (e) {
      setError(e.message);
    }
  }

  function toggle(id) {
    setSelected((ids) => (ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]));
  }

  return (
    <aside className="sidebar">
      <h2>Documents</h2>
      <label className="upload">
        {busy ? "Uploading…" : "Upload PDF"}
        <input type="file" accept="application/pdf" onChange={upload} disabled={busy} />
      </label>
      <p className="hint">Up to 10 MB. Text PDFs only (no scans).</p>
      {(error || loadError) && <p className="error" role="alert">{error || loadError}</p>}

      {documents.length === 0 && <p className="hint">No documents yet.</p>}
      <ul className="doc-list">
        {documents.map((doc) => (
          <li key={doc.id}>
            <label>
              <input
                type="checkbox"
                checked={selected.includes(doc.id)}
                disabled={doc.status !== "ready"}
                onChange={() => toggle(doc.id)}
              />
              <span className="doc-name">{doc.filename}</span>
            </label>
            <div className="doc-meta">
              <span className={`status ${doc.status}`}>{doc.status}</span>
              {doc.status === "ready" && <span>{doc.page_count} pages</span>}
              <button className="link" onClick={() => remove(doc)}>Delete</button>
            </div>
            {doc.error && <p className="error">{doc.error}</p>}
          </li>
        ))}
      </ul>
      {documents.length > 1 && (
        <p className="hint">Tick documents to search only those. None ticked searches all.</p>
      )}
    </aside>
  );
}
