import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api.js";

function Sources({ sources, onError }) {
  async function open(source) {
    // Open the tab right away, otherwise pop-up blockers stop it after the await.
    const tab = window.open("", "_blank");
    try {
      const { url } = await api.documentUrl(source.document_id);
      tab.opener = null;
      tab.location.href = `${url}#page=${source.page}`;
    } catch (e) {
      tab?.close();
      onError(e.message);
    }
  }

  return (
    <ul className="sources">
      {sources.map((s) => (
        <li key={s.number}>
          <button className="link" onClick={() => open(s)}>
            [{s.number}] {s.filename}, page {s.page}
          </button>
          <details>
            <summary>Show passage</summary>
            <p>{s.snippet}</p>
          </details>
        </li>
      ))}
    </ul>
  );
}

export default function Chat({ selected, ready }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const bottom = useRef(null);

  useEffect(() => {
    api.history().then(setMessages).catch((e) => setError(e.message));
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, pending]);

  async function submit(event) {
    event.preventDefault();
    const text = question.trim();
    if (!text || pending) return;
    setPending(text);
    setQuestion("");
    setError("");
    try {
      const reply = await api.ask(text, selected);
      setMessages((all) => [...all, { question: text, ...reply }]);
    } catch (e) {
      setError(e.message);
      setQuestion(text);
    } finally {
      setPending("");
    }
  }

  return (
    <section className="chat">
      <header>
        <h1>Document Chatbot</h1>
        <p className="hint">
          Answers come only from your PDFs, with file and page references. Each question is
          answered on its own.
        </p>
      </header>

      <div className="messages" aria-live="polite">
        {messages.length === 0 && !pending && (
          <p className="hint">Upload a PDF, wait until it is ready, then ask a question.</p>
        )}
        {messages.map((m, i) => (
          <article key={i}>
            <p className="question">{m.question}</p>
            <div className={`answer ${m.found ? "" : "not-found"}`}>
              <p>{m.answer}</p>
              {m.sources.length > 0 && <Sources sources={m.sources} onError={setError} />}
            </div>
          </article>
        ))}
        {pending && (
          <article>
            <p className="question">{pending}</p>
            <p className="hint">Searching your documents…</p>
          </article>
        )}
        <div ref={bottom} />
      </div>

      {error && <p className="error" role="alert">{error}</p>}
      <form onSubmit={submit}>
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder={ready ? "Ask about your documents" : "Upload a PDF first"}
          maxLength={1000}
          disabled={!ready}
          aria-label="Question"
        />
        <button type="submit" disabled={!ready || !!pending || !question.trim()}>Ask</button>
      </form>
    </section>
  );
}
