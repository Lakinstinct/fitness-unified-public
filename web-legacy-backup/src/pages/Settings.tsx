import { useState } from "react";

import { apiBase, logout, setApiBase, type Me } from "../lib/api";

export default function Settings({ user, onSignOut }: { user: Me; onSignOut: () => void }) {
  const [base, setBase] = useState(apiBase());
  const [saved, setSaved] = useState(false);

  return (
    <div className="page">
      <h1 className="h1">Settings</h1>

      <div className="card">
        <div className="row">
          <div className="row-meta">Signed in as</div>
          <div className="row-title">{user.username}</div>
        </div>
        <div className="row">
          <div className="row-meta">Role</div>
          <div className="row-title">{user.is_admin ? "Administrator" : "Member"}</div>
        </div>
        <div className="row">
          <div className="row-meta">Weight unit</div>
          <div className="row-title">{user.weight_unit}</div>
        </div>
        <div className="row">
          <div className="row-meta">Week starts</div>
          <div className="row-title">{user.week_start}</div>
        </div>
      </div>

      <h2 className="h2">Server</h2>
      <p className="sub">
        Leave empty to use this page's own address. A phone sets the address it paired with.
      </p>
      <input
        className="field"
        placeholder="http://192.168.1.6:8080"
        value={base}
        onChange={(event) => setBase(event.target.value)}
      />
      <button
        className="btn secondary"
        onClick={() => {
          setApiBase(base);
          setSaved(true);
        }}
      >
        Save address
      </button>
      {saved && <p className="sub">Saved. Reload the app to use it.</p>}

      <h2 className="h2">Session</h2>
      <button
        className="btn secondary"
        onClick={async () => {
          await logout();
          onSignOut();
        }}
      >
        Sign out
      </button>
    </div>
  );
}
