import { useState } from "react";

import { api, login, register, type Me } from "../lib/api";

export default function Login({ onSignedIn }: { onSignedIn: (user: Me) => void }) {
  const [mode, setMode] = useState<"signin" | "create">("signin");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (mode === "create") {
        await register(username.trim(), password);
      }
      await login(username.trim(), password);
      onSignedIn(await api<Me>("/auth/me"));
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Something went wrong");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <h1 className="h1">Fitness Unified</h1>
      <p className="sub">
        {mode === "signin"
          ? "Sign in to your own server. Your data stays on it."
          : "Create the account. The first account on a fresh server is the administrator."}
      </p>

      <form onSubmit={submit}>
        <label className="label" htmlFor="username">
          Username
        </label>
        <input
          id="username"
          className="field"
          autoComplete="username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
        />
        <label className="label" htmlFor="password">
          Password
        </label>
        <input
          id="password"
          className="field"
          type="password"
          autoComplete={mode === "create" ? "new-password" : "current-password"}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
        />
        {error && <p className="error">{error}</p>}
        <button className="btn" type="submit" disabled={busy || !username || !password}>
          {mode === "signin" ? "Sign in" : "Create account and sign in"}
        </button>
      </form>

      <button
        className="btn ghost"
        onClick={() => {
          setMode(mode === "signin" ? "create" : "signin");
          setError(null);
        }}
      >
        {mode === "signin" ? "No account yet? Create one" : "I already have an account"}
      </button>
    </div>
  );
}
