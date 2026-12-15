import { useCallback, useEffect, useState } from "react";

import {
  api,
  type Exercise,
  type Me,
  type TodayResponse,
  type WorkoutSession,
  type WorkoutSet,
} from "../lib/api";

interface Draft {
  weight: string;
  reps: string;
}

export default function Today({ user }: { user: Me }) {
  const [today, setToday] = useState<TodayResponse | null>(null);
  const [session, setSession] = useState<WorkoutSession | null>(null);
  const [drafts, setDrafts] = useState<Record<string, Draft>>({});
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Exercise[]>([]);
  const [extra, setExtra] = useState<Exercise[]>([]);

  const load = useCallback(async () => {
    try {
      setToday(await api<TodayResponse>("/training/today"));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not load today");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function start(dayId: string | null, name?: string) {
    setBusy(true);
    setError(null);
    try {
      const created = await api<WorkoutSession>("/training/sessions", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ routine_day_id: dayId, name: name ?? today?.day?.name }),
      });
      setSession(created);
      const seeded: Record<string, Draft> = {};
      for (const item of today?.day?.exercises ?? []) {
        for (let index = 0; index < item.target_sets; index += 1) {
          seeded[`${item.exercise_id}-${index}`] = { weight: "", reps: "" };
        }
      }
      setDrafts(seeded);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not start");
    } finally {
      setBusy(false);
    }
  }

  async function logSet(exerciseId: string, slot: number, bodyweight = false) {
    if (!session) return;
    const draft = drafts[`${exerciseId}-${slot}`] ?? { weight: "", reps: "" };
    const weight = Number(draft.weight);
    const reps = Number(draft.reps);
    if (!reps) {
      setError("Reps are needed for a set.");
      return;
    }
    setBusy(true);
    try {
      const created = await api<WorkoutSet>(`/training/sessions/${session.id}/sets`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          exercise_id: exerciseId,
          weight_kg: bodyweight ? 0 : weight || 0,
          reps,
          is_bodyweight: bodyweight,
        }),
      });
      setSession({ ...session, sets: [...session.sets, created] });
      setDrafts({ ...drafts, [`${exerciseId}-${slot}`]: { weight: "", reps: "" } });
      setError(null);
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Could not log the set");
    } finally {
      setBusy(false);
    }
  }

  async function finish() {
    if (!session) return;
    setBusy(true);
    try {
      const finished = await api<WorkoutSession>(`/training/sessions/${session.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ended_at: new Date().toISOString() }),
      });
      setSession(finished);
    } finally {
      setBusy(false);
    }
  }

  async function search(value: string) {
    setQuery(value);
    if (value.trim().length < 2) {
      setResults([]);
      return;
    }
    const found = await api<{ items: Exercise[] }>(
      `/exercises?search=${encodeURIComponent(value.trim())}&limit=8`,
    );
    setResults(found.items);
  }

  function addExercise(exercise: Exercise) {
    setAdding(false);
    setResults([]);
    setQuery("");
    setDrafts({ ...drafts, [`${exercise.id}-0`]: { weight: "", reps: "" } });
    setExtra([...extra, exercise]);
  }

  const loggedByExercise = (exerciseId: string) =>
    (session?.sets ?? []).filter((item) => item.exercise_id === exerciseId && !item.is_bodyweight).length;

  const volume = (session?.sets ?? []).reduce(
    (total, item) => total + (item.weight_kg ?? 0) * (item.reps ?? 0),
    0,
  );

  return (
    <div className="page">
      <h1 className="h1">Today</h1>
      <p className="sub">
        {new Date().toLocaleDateString(undefined, {
          weekday: "long",
          day: "numeric",
          month: "long",
        })}
        {user.week_start === "sunday" ? " · week starts Sunday" : ""}
      </p>

      {error && <p className="error">{error}</p>}

      {!session && (
        <>
          {today?.day && !today.day.is_rest_day ? (
            <div className="card">
              <div className="row">
                <div>
                  <div className="row-title">{today.day.name}</div>
                  <div className="row-meta">
                    {today.day.exercises.length} exercises · {today.routine?.name}
                  </div>
                </div>
                <button className="btn" style={{ width: "auto" }} disabled={busy} onClick={() => start(today.day!.id)}>
                  Start
                </button>
              </div>
              {today.day.exercises.map((item) => (
                <div className="row" key={item.id}>
                  <div className="row-title ex-name">{item.exercise_name ?? item.exercise_id}</div>
                  <div className="row-meta">
                    {item.target_sets} × {item.target_reps ?? "—"}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="card">
              <div className="row-title">
                {today?.reason === "rest-day" ? "Rest day" : "No plan yet"}
              </div>
              <div className="row-meta" style={{ marginBottom: 12 }}>
                {today?.reason === "rest-day"
                  ? "Nothing scheduled today. You can still train."
                  : "Start a workout and pick the exercises as you go."}
              </div>
              <button className="btn" disabled={busy} onClick={() => start(null, "Workout")}>
                Start a workout
              </button>
            </div>
          )}
        </>
      )}

      {session && (
        <>
          <div className="card">
            <div className="row">
              <div>
                <div className="row-title">{session.name}</div>
                <div className="row-meta">
                  {session.sets.length} sets · {Math.round(volume)} kg lifted
                </div>
              </div>
              {session.ended_at ? (
                <span className="pill">Finished</span>
              ) : (
                <button className="btn" style={{ width: "auto" }} disabled={busy} onClick={finish}>
                  Finish
                </button>
              )}
            </div>
          </div>

          {(today?.day?.exercises ?? []).map((item) => (
            <div className="card" key={item.id}>
              <div className="row">
                <div className="row-title ex-name">{item.exercise_name ?? item.exercise_id}</div>
                <div className="row-meta">
                  {loggedByExercise(item.exercise_id)}/{item.target_sets} sets
                </div>
              </div>
              {Array.from({ length: item.target_sets }).map((_, slot) => {
                const draft = drafts[`${item.exercise_id}-${slot}`] ?? { weight: "", reps: "" };
                return (
                  <div className="setgrid" key={slot}>
                    <div className="setnum">{slot + 1}</div>
                    <input
                      inputMode="decimal"
                      placeholder="kg"
                      value={draft.weight}
                      onChange={(event) =>
                        setDrafts({
                          ...drafts,
                          [`${item.exercise_id}-${slot}`]: { ...draft, weight: event.target.value },
                        })
                      }
                    />
                    <input
                      inputMode="numeric"
                      placeholder="reps"
                      value={draft.reps}
                      onChange={(event) =>
                        setDrafts({
                          ...drafts,
                          [`${item.exercise_id}-${slot}`]: { ...draft, reps: event.target.value },
                        })
                      }
                    />
                    <button
                      className="btn ghost"
                      disabled={busy}
                      onClick={() => logSet(item.exercise_id, slot)}
                    >
                      Log
                    </button>
                  </div>
                );
              })}
            </div>
          ))}

          {extra.map((exercise) => (
            <div className="card" key={exercise.id}>
              <div className="row">
                <div className="row-title ex-name">{exercise.name}</div>
                <div className="row-meta">{loggedByExercise(exercise.id)} sets</div>
              </div>
              <div className="setgrid">
                <div className="setnum">1</div>
                <input
                  inputMode="decimal"
                  placeholder="kg"
                  value={drafts[`${exercise.id}-0`]?.weight ?? ""}
                  onChange={(event) =>
                    setDrafts({
                      ...drafts,
                      [`${exercise.id}-0`]: {
                        weight: event.target.value,
                        reps: drafts[`${exercise.id}-0`]?.reps ?? "",
                      },
                    })
                  }
                />
                <input
                  inputMode="numeric"
                  placeholder="reps"
                  value={drafts[`${exercise.id}-0`]?.reps ?? ""}
                  onChange={(event) =>
                    setDrafts({
                      ...drafts,
                      [`${exercise.id}-0`]: {
                        weight: drafts[`${exercise.id}-0`]?.weight ?? "",
                        reps: event.target.value,
                      },
                    })
                  }
                />
                <button className="btn ghost" disabled={busy} onClick={() => logSet(exercise.id, 0)}>
                  Log
                </button>
              </div>
            </div>
          ))}

          {session.sets.length > 0 && (
            <div className="card flat">
              <table className="data">
                <thead>
                  <tr>
                    <th>Set</th>
                    <th>Exercise</th>
                    <th>kg</th>
                    <th>Reps</th>
                  </tr>
                </thead>
                <tbody>
                  {session.sets.map((item, index) => (
                    <tr key={item.id}>
                      <td>{index + 1}</td>
                      <td className="ex-name">{item.exercise_name ?? item.exercise_id}</td>
                      <td>{item.is_bodyweight ? "BW" : item.weight_kg ?? "—"}</td>
                      <td>{item.reps ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {!session.ended_at && (
            <>
              {adding ? (
                <div className="card">
                  <label className="label" htmlFor="search">
                    Add an exercise
                  </label>
                  <input
                    id="search"
                    className="field"
                    autoFocus
                    placeholder="Search the catalogue"
                    value={query}
                    onChange={(event) => search(event.target.value)}
                  />
                  {results.map((exercise) => (
                    <div className="row" key={exercise.id} onClick={() => addExercise(exercise)}>
                      <div className="row-title ex-name">{exercise.name}</div>
                      <div className="row-meta">{exercise.equipment ?? ""}</div>
                    </div>
                  ))}
                  <button className="btn ghost" onClick={() => setAdding(false)}>
                    Cancel
                  </button>
                </div>
              ) : (
                <button className="btn secondary" onClick={() => setAdding(true)}>
                  Add an exercise
                </button>
              )}
            </>
          )}
        </>
      )}
    </div>
  );
}
