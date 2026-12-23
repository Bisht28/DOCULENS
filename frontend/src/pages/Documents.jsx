import { useEffect, useState } from "react";
import { useDropzone } from "react-dropzone";
import { useNavigate } from "react-router-dom";

import { Badge, Empty, ErrorNote, PageHeader, Spinner, formatDate } from "../components/ui.jsx";
import { useDeleteDocument, useDocument, useDocuments, useUploadDocument } from "../hooks/useDocuments";
import { api, errorMessage } from "../lib/api";
import { useChatStore } from "../store";

const ACCEPT = {
  "text/plain": [".txt"],
  "application/pdf": [".pdf"],
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"],
  "image/png": [".png"],
  "image/jpeg": [".jpg", ".jpeg"],
};

function UploadBox() {
  const upload = useUploadDocument();
  const [results, setResults] = useState([]);

  // Upload messages are a short confirmation, not a record: clear them after a while
  // so they don't linger after the file is deleted.
  useEffect(() => {
    if (results.length === 0) return;
    const timer = setTimeout(() => setResults([]), 8000);
    return () => clearTimeout(timer);
  }, [results]);

  const onDrop = async (accepted, rejected) => {
    const next = rejected.map(({ file }) => ({
      name: file.name,
      error: "Unsupported file type",
    }));
    for (const file of accepted) {
      try {
        const doc = await upload.mutateAsync(file);
        next.push({ name: file.name, chunks: doc.chunk_count });
      } catch (error) {
        next.push({ name: file.name, error: errorMessage(error) });
      }
    }
    setResults(next);
  };

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop,
    accept: ACCEPT,
    disabled: upload.isPending,
  });

  return (
    <div className="mb-8">
      <div
        {...getRootProps()}
        className={`cursor-pointer rounded-xl border-2 border-dashed px-6 py-10 text-center transition ${
          isDragActive ? "border-indigo-500 bg-indigo-50" : "border-slate-300 bg-white hover:border-slate-400"
        }`}
      >
        <input {...getInputProps()} aria-label="Upload documents" />
        {upload.isPending ? (
          <div className="flex justify-center"><Spinner label="Reading and indexing…" /></div>
        ) : (
          <>
            <p className="text-sm font-medium text-slate-700">
              Drop files here, or click to choose
            </p>
            <p className="mt-1 text-xs text-slate-500">PDF, DOCX, TXT, PNG or JPG, up to 50 MB</p>
          </>
        )}
      </div>

      {results.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm">
          {results.map((result, i) => (
            <li key={i} className={result.error ? "text-red-700" : "text-emerald-700"}>
              {result.error
                ? `${result.name}: ${result.error}`
                : `${result.name}: indexed as ${result.chunks} chunk${result.chunks === 1 ? "" : "s"}`}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Preview({ id, onClose }) {
  const { data, isLoading, error } = useDocument(id);

  return (
    <div className="card mt-6 p-5">
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="min-w-0 truncate text-sm font-semibold text-slate-800">
          {data?.filename || "Extracted text"}
        </h2>
        <button className="btn-ghost" onClick={onClose}>Close</button>
      </div>
      {isLoading && <Spinner />}
      {error && <ErrorNote>{errorMessage(error)}</ErrorNote>}
      {data && (
        <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-4 font-sans text-sm text-slate-700">
          {data.content?.trim() || "No text could be extracted from this file."}
        </pre>
      )}
    </div>
  );
}

export default function Documents() {
  const { data, isLoading, error } = useDocuments();
  const remove = useDeleteDocument();
  const [previewId, setPreviewId] = useState(null);
  const setDocumentId = useChatStore((state) => state.setDocumentId);
  const navigate = useNavigate();

  const onDelete = (doc) => {
    if (!window.confirm(`Delete "${doc.filename}"? This cannot be undone.`)) return;
    if (previewId === doc.id) setPreviewId(null);
    remove.mutate(doc.id);
  };

  const onAsk = (doc) => {
    setDocumentId(doc.id);
    navigate("/query");
  };

  return (
    <>
      <PageHeader title="Documents" subtitle="Each upload is split into chunks and indexed for search." />
      <UploadBox />

      {isLoading && <Spinner />}
      {error && <ErrorNote>{errorMessage(error)}</ErrorNote>}
      {remove.error && <ErrorNote>{errorMessage(remove.error)}</ErrorNote>}

      {data?.length === 0 && <Empty>No documents yet.</Empty>}

      {data?.length > 0 && (
        <div className="card overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
              <tr>
                <th className="px-5 py-3 font-medium">Name</th>
                <th className="px-3 py-3 font-medium">Language</th>
                <th className="hidden px-3 py-3 font-medium sm:table-cell">Chunks</th>
                <th className="hidden px-3 py-3 font-medium xl:table-cell">Uploaded</th>
                <th className="px-5 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {data.map((doc) => (
                <tr key={doc.id}>
                  <td className="max-w-[11rem] truncate px-5 py-3 font-medium text-slate-800">{doc.filename}</td>
                  <td className="px-3 py-3"><Badge>{doc.language || "unknown"}</Badge></td>
                  <td className="hidden px-3 py-3 tabular-nums text-slate-600 sm:table-cell">{doc.chunk_count}</td>
                  <td className="hidden whitespace-nowrap px-3 py-3 text-slate-500 xl:table-cell">{formatDate(doc.created_at)}</td>
                  <td className="whitespace-nowrap px-5 py-3 text-right">
                    <button className="btn-ghost" onClick={() => onAsk(doc)}>Ask</button>
                    <button className="btn-ghost" onClick={() => setPreviewId(doc.id)}>View text</button>
                    <a className="btn-ghost" href={api.downloadUrl(doc.id)}>Download</a>
                    <button
                      className="btn-ghost text-red-600 hover:bg-red-50"
                      onClick={() => onDelete(doc)}
                      disabled={remove.isPending}
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {previewId != null && <Preview id={previewId} onClose={() => setPreviewId(null)} />}
    </>
  );
}
