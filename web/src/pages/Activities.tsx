import { useCallback, useEffect, useState } from "react";

import {
  api,
  uploadActivity,
  waitForImport,
  type ActivitySummary,
  type ImportJob,
} from "../lib/api";

function duration(seconds: number | null): string {
  if (!seconds) return "—";
  const total = Math.round(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (hours) return `${hours}h ${minutes}m`;
  return `${minutes}m ${total % 60}s`;
}

function distance(metres: number | null): string {
  if (!metres) return "—";
  return metres >= 1000 ? `${(metres / 1000).toFixed(2)} km` : `${Math.round(metres)} m`;
}

export default function Activities() {
  const [items, setItems] = useState<ActivitySummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [job, setJob] = useState<ImportJob | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const listing = await api<{ items: ActivitySummary[] }>("/activities?limit=50");
      setItems(listing.items);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not load activities");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function onFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setError(null);
    setJob(null);
    try {
      const accepted = await uploadActivity(file);
      const finished = await waitForImport(accepted.job_id);
      setJob(finished);
      if (finished.status === "done") await load();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Import failed");
    } finally {
      setBusy(false);
      event.target.value = "";
    }
  }

  return (
    <div className="page">
      <h1 className="h1">Activities</h1>
      <p className="sub">Imported from a watch or a phone: FIT, GPX or TCX.</p>

      {error && <p className="error">{error}</p>}

      <div className="card">
        <div className="row-title">Import a file</div>
        <div className="row-meta" style={{ marginBottom: 12 }}>
          A strength FIT keeps its sets, with the exercise, weight and reps.
        </div>
        <label className={`btn ${busy ? "" : ""}`} style={{ display: "block", textAlign: "center" }}>
          Choose a file
          <input
            type="file"
            accept=".fit,.gpx,.tcx"
            onChange={onFile}
            disabled={busy}
            style={{ display: "none" }}
          />
        </label>
        {busy && <div className="row-meta" style={{ marginTop: 10 }}>Importing…</div>}
        {job && job.status === "failed" && <p className="error">{job.error}</p>}
        {job && job.status === "done" && (
          <div className="row-meta" style={{ marginTop: 10 }}>
            Imported.{" "}
            {job.activity_id && (
              <a className="accent" href={`#/activity/${job.activity_id}`}>
                Open it
              </a>
            )}
          </div>
        )}
      </div>

      {items.length === 0 && !busy && <div className="empty">No activities yet.</div>}

      {items.map((item) => (
        <a key={item.id} href={`#/activity/${item.id}`} style={{ textDecoration: "none", color: "inherit" }}>
          <div className="card">
            <div className="row">
              <div>
                <div className="row-title">{item.name ?? "Activity"}</div>
                <div className="row-meta">
                  {new Date(item.start_time).toLocaleString()} · {item.activity_type}
                </div>
              </div>
              <div className="row-meta" style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                {item.distance_m ? `${distance(item.distance_m)} · ` : ""}
                {duration(item.total_elapsed_time_s)}
              </div>
            </div>
          </div>
        </a>
      ))}
    </div>
  );
}
