import { useEffect, useRef, useState } from "react";

import { ErrorNote, PageHeader, Spinner } from "../components/ui.jsx";
import { useDocuments } from "../hooks/useDocuments";
import { useAsk } from "../hooks/useQuery";
import { errorMessage } from "../lib/api";
import { useChatStore } from "../store";

function Sources({ sources }) {
  if (!sources?.length) return null;
  return (
    <details className="mt-3 text-sm">
      <summary className="cursor-pointer select-none font-medium text-slate-600">
        {sources.length} source{sources.length === 1 ? "" : "s"}
      </summary>
      <ol className="mt-2 space-y-2">
        {sources.map((source, i) => (
          <li key={i} className="rounded-lg bg-slate-50 p-3">
            <div className="mb-1 flex justify-between gap-3 text-xs text-slate-500">
              <span className="min-w-0 truncate">
                [{i + 1}] {source.filename || `Document ${source.document_id}`}, chunk {source.chunk_index + 1}
              </span>
              <span className="shrink-0 tabular-nums">match {(source.score * 100).toFixed(0)}%</span>
            </div>
            <p className="whitespace-pre-wrap break-words text-slate-700">{source.text}</p>
          </li>
        ))}
      </ol>
    </details>
  );
}

function Message({ message }) {
  if (message.role === "user") {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-2 text-sm text-white">
          {message.text}
        </div>
      </div>
    );
  }
  return (
    <div className="card max-w-[95%] px-4 py-3">
      {message.error ? (
        <ErrorNote>{message.error}</ErrorNote>
      ) : (
        <>
          {message.text && (
            <p className="whitespace-pre-wrap break-words text-sm text-slate-800">{message.text}</p>
          )}
          <Sources sources={message.sources} />
        </>
      )}
    </div>
  );
}

export default function Query() {
  const { documentId, messages, setDocumentId, addMessage, clear } = useChatStore();
  const documents = useDocuments();
  const ask = useAsk();
  const [question, setQuestion] = useState("");
  const bottom = useRef(null);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, ask.isPending]);

  const submit = async (event) => {
    event.preventDefault();
    const text = question.trim();
    if (!text || ask.isPending) return;

    setQuestion("");
    addMessage({ role: "user", text });
    try {
      // Earlier turns let the backend understand follow-ups like "how many credits does it have?"
      const history = messages
        .filter((m) => m.text && !m.error)
        .slice(-6)
        .map((m) => ({ role: m.role, text: m.text }));
      const body = { question: text, history };
      if (documentId != null) body.document_id = documentId;
      const data = await ask.mutateAsync(body);
      addMessage({ role: "assistant", text: data.answer, sources: data.sources });
    } catch (error) {
      addMessage({ role: "assistant", error: errorMessage(error) });
    }
  };

  return (
    <div className="flex min-h-[calc(100vh-4rem)] flex-col">
      <PageHeader title="Ask" subtitle="Answers come from your documents, with the passages used.">
        {messages.length > 0 && (
          <button className="btn-ghost" onClick={clear}>Clear conversation</button>
        )}
      </PageHeader>

      <div className="mb-4">
        <label className="block text-xs font-medium text-slate-600">
          Search in
          <select
            className="input mt-1"
            value={documentId ?? ""}
            onChange={(e) => setDocumentId(e.target.value === "" ? null : Number(e.target.value))}
          >
            <option value="">All documents</option>
            {documents.data?.map((doc) => (
              <option key={doc.id} value={doc.id}>{doc.filename}</option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex-1 space-y-4 pb-4">
        {messages.length === 0 && (
          <p className="py-12 text-center text-sm text-slate-400">
            {documents.data?.length === 0
              ? "Upload a document first, then ask about it here."
              : "Ask a question about your documents."}
          </p>
        )}
        {messages.map((message, i) => <Message key={i} message={message} />)}
        {ask.isPending && <Spinner label="Thinking…" />}
        <div ref={bottom} />
      </div>

      <form onSubmit={submit} className="sticky bottom-0 flex gap-2 bg-slate-50 py-3">
        <input
          className="input"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="What would you like to know?"
          aria-label="Question"
          autoFocus
        />
        <button className="btn shrink-0" disabled={!question.trim() || ask.isPending}>
          Ask
        </button>
      </form>
    </div>
  );
}
