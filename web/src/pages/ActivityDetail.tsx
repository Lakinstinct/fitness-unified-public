import { useEffect, useState } from "react";

import { api, type ActivityDetail } from "../lib/api";

export default function ActivityDetail({ id, onBack }: { id: string; onBack: () => void }) {
  const [activity, setActivity] = useState<ActivityDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        setActivity(await api<ActivityDetail>(`/activities/${id}`));
      } catch (problem) {
        setError(problem instanceof Error ? problem.message : "Could not load the activity");
      }
    })();
  }, [id]);

  if (error) {
    return (
      <div className="page">
        <p className="error">{error}</p>
        <button className="btn secondary" onClick={onBack}>
          Back
        </button>
      </div>
    );
  }

  if (!activity) return <div className="page" />;

  const active = activity.sets.filter((item) => item.set_type !== "rest");
  const volume = active.reduce((total, item) => total + (item.weight_kg ?? 0) * (item.repetitions ?? 0), 0);

  return (
    <div className="page">
      <button className="btn ghost" onClick={onBack}>
        ‹ Activities
      </button>
      <h1 className="h1">{activity.name ?? "Activity"}</h1>
      <p className="sub">
        {new Date(activity.start_time).toLocaleString()} · {activity.activity_type} · {activity.source}
      </p>

      <div className="card">
        <div className="row">
          <div className="row-meta">Duration</div>
          <div className="row-title">
            {activity.total_elapsed_time_s
              ? `${Math.round(activity.total_elapsed_time_s / 60)} min`
              : "—"}
          </div>
        </div>
        <div className="row">
          <div className="row-meta">Distance</div>
          <div className="row-title">
            {activity.distance_m ? `${(activity.distance_m / 1000).toFixed(2)} km` : "—"}
          </div>
        </div>
        <div className="row">
          <div className="row-meta">Heart rate</div>
          <div className="row-title">
            {activity.average_hr ? `${activity.average_hr} avg · ${activity.max_hr} max` : "—"}
          </div>
        </div>
        <div className="row">
          <div className="row-meta">Calories</div>
          <div className="row-title">{activity.calories ?? "—"}</div>
        </div>
        {activity.tracker_manufacturer && (
          <div className="row">
            <div className="row-meta">Recorded by</div>
            <div className="row-title">{activity.tracker_manufacturer}</div>
          </div>
        )}
      </div>

      {active.length > 0 && (
        <>
          <h2 className="h2">Sets</h2>
          <p className="sub">
            {active.length} sets · {Math.round(volume)} kg lifted
          </p>
          <div className="card flat">
            <table className="data">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Exercise</th>
                  <th>kg</th>
                  <th>Reps</th>
                  <th>Type</th>
                </tr>
              </thead>
              <tbody>
                {active.map((item, index) => (
                  <tr key={item.id}>
                    <td>{index + 1}</td>
                    <td className="ex-name">{item.exercise_name ?? "Unknown exercise"}</td>
                    <td>{item.weight_kg ?? 0}</td>
                    <td>{item.repetitions ?? "—"}</td>
                    <td>{item.set_type ?? "active"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {activity.laps.length > 0 && (
        <>
          <h2 className="h2">Laps</h2>
          <div className="card flat">
            <table className="data">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Time</th>
                  <th>Distance</th>
                  <th>HR</th>
                </tr>
              </thead>
              <tbody>
                {activity.laps.map((lap) => (
                  <tr key={lap.index}>
                    <td>{lap.index + 1}</td>
                    <td>{lap.elapsed_time_s ? `${Math.round(lap.elapsed_time_s)}s` : "—"}</td>
                    <td>{lap.distance_m ? `${Math.round(lap.distance_m)} m` : "—"}</td>
                    <td>{lap.average_hr ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {Object.keys(activity.streams).length > 0 && (
        <>
          <h2 className="h2">Streams</h2>
          <div className="card">
            {Object.entries(activity.streams).map(([name, samples]) => (
              <div className="row" key={name}>
                <div className="row-meta">{name}</div>
                <div className="row-meta">{samples} samples</div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
