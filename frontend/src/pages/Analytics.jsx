import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Empty, ErrorNote, PageHeader, Spinner, StatCard } from "../components/ui.jsx";
import { useSummary } from "../hooks/useAnalytics";
import { errorMessage } from "../lib/api";

const TYPE_LABELS = {
  "application/pdf": "PDF",
  "text/plain": "Text",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "Word",
  "image/png": "PNG",
  "image/jpeg": "JPEG",
};

function CountChart({ title, rows }) {
  return (
    <div className="card p-5">
      <h2 className="mb-4 text-sm font-semibold text-slate-700">{title}</h2>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: -20 }}>
          <CartesianGrid stroke="#e2e8f0" vertical={false} />
          <XAxis dataKey="name" tick={{ fontSize: 12, fill: "#64748b" }} tickLine={false} axisLine={{ stroke: "#cbd5e1" }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: "#64748b" }} tickLine={false} axisLine={false} />
          <Tooltip cursor={{ fill: "#f1f5f9" }} />
          <Bar dataKey="count" name="Documents" fill="#4f46e5" isAnimationActive={false} radius={[4, 4, 0, 0]} maxBarSize={48} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

export default function Analytics() {
  const { data, isLoading, error } = useSummary();

  return (
    <>
      <PageHeader title="Analytics" subtitle="What is in your library." />
      {isLoading && <Spinner />}
      {error && <ErrorNote>{errorMessage(error)}</ErrorNote>}

      {data && (
        <>
          <div className="grid gap-4 sm:grid-cols-3">
            <StatCard label="Documents" value={data.documents} />
            <StatCard label="Searchable chunks" value={data.chunks} />
            <StatCard label="Characters of text" value={data.characters.toLocaleString()} />
          </div>

          {data.documents === 0 ? (
            <div className="mt-6"><Empty>Upload documents to see breakdowns.</Empty></div>
          ) : (
            <div className="mt-6 grid gap-4 lg:grid-cols-2">
              <CountChart
                title="Documents by language"
                rows={data.by_language.map((row) => ({ ...row, name: row.name.toUpperCase() }))}
              />
              <CountChart
                title="Documents by file type"
                rows={data.by_file_type.map((row) => ({ ...row, name: TYPE_LABELS[row.name] || row.name }))}
              />
            </div>
          )}
        </>
      )}
    </>
  );
}
