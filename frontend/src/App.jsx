import { useCallback, useEffect, useState } from "react";
import Chat from "./components/Chat.jsx";
import Documents from "./components/Documents.jsx";
import { api } from "./lib/api.js";

export default function App() {
  const [documents, setDocuments] = useState([]);
  const [selected, setSelected] = useState([]);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const list = await api.listDocuments();
      setDocuments(list);
      setSelected((ids) => ids.filter((id) => list.some((d) => d.id === id)));
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  // Poll only while something is still being processed.
  const processing = documents.some((d) => d.status === "processing");
  useEffect(() => {
    if (!processing) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [processing, refresh]);

  return (
    <main className="layout">
      <Documents
        documents={documents}
        selected={selected}
        setSelected={setSelected}
        refresh={refresh}
        loadError={error}
      />
      <Chat selected={selected} ready={documents.some((d) => d.status === "ready")} />
    </main>
  );
}
