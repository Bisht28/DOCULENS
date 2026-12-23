import { Link } from "react-router-dom";

import { Badge, Empty, ErrorNote, PageHeader, Spinner, StatCard, formatDate } from "../components/ui.jsx";
import { useSummary } from "../hooks/useAnalytics";
import { useDocuments } from "../hooks/useDocuments";
import { errorMessage } from "../lib/api";

export default function Dashboard() {
  const summary = useSummary();
  const documents = useDocuments();
  const error = summary.error || documents.error;

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Upload documents, then ask questions about them.">
        <Link to="/documents" className="btn">Upload a document</Link>
      </PageHeader>

      {error && <ErrorNote>{errorMessage(error)}</ErrorNote>}
      {(summary.isLoading || documents.isLoading) && <Spinner />}

      {summary.data && (
        <div className="grid gap-4 sm:grid-cols-3">
          <StatCard label="Documents" value={summary.data.documents} />
          <StatCard label="Searchable chunks" value={summary.data.chunks} />
          <StatCard label="Languages" value={summary.data.by_language.length} />
        </div>
      )}

      {documents.data && (
        <section className="mt-8">
          <h2 className="mb-3 text-sm font-semibold text-slate-700">Recent documents</h2>
          {documents.data.length === 0 ? (
            <Empty>No documents yet. Upload one to get started.</Empty>
          ) : (
            <ul className="card divide-y divide-slate-100">
              {documents.data.slice(0, 5).map((doc) => (
                <li key={doc.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <span className="min-w-0 truncate text-sm font-medium text-slate-800">{doc.filename}</span>
                  <span className="flex shrink-0 items-center gap-3 text-xs text-slate-500">
                    <Badge>{doc.language || "unknown"}</Badge>
                    {formatDate(doc.created_at)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}
