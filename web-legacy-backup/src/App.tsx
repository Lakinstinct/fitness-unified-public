import { useEffect, useState } from "react";

import ActivityDetail from "./pages/ActivityDetail";
import Activities from "./pages/Activities";
import Login from "./pages/Login";
import Settings from "./pages/Settings";
import Today from "./pages/Today";
import type { Me } from "./lib/api";

type Route = { name: "today" } | { name: "activities" } | { name: "activity"; id: string } | { name: "settings" };

function readRoute(): Route {
  const hash = window.location.hash.replace(/^#\/?/, "");
  if (hash.startsWith("activity/")) return { name: "activity", id: hash.slice("activity/".length) };
  if (hash.startsWith("activities")) return { name: "activities" };
  if (hash.startsWith("settings")) return { name: "settings" };
  return { name: "today" };
}

export default function App({
  user,
  setUser,
}: {
  user: Me | null;
  setUser: (user: Me | null) => void;
}) {
  const [route, setRoute] = useState<Route>(readRoute);

  useEffect(() => {
    const onHash = () => setRoute(readRoute());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  if (!user) return <Login onSignedIn={setUser} />;

  const go = (target: string) => {
    window.location.hash = target;
  };

  return (
    <>
      {route.name === "today" && <Today user={user} />}
      {route.name === "activities" && <Activities />}
      {route.name === "activity" && <ActivityDetail id={route.id} onBack={() => go("activities")} />}
      {route.name === "settings" && <Settings user={user} onSignOut={() => setUser(null)} />}

      <nav className="tabbar">
        <button
          className={`tab ${route.name === "today" ? "on" : ""}`}
          onClick={() => go("today")}
        >
          <span className="glyph">◎</span>
          Today
        </button>
        <button
          className={`tab ${route.name === "activities" || route.name === "activity" ? "on" : ""}`}
          onClick={() => go("activities")}
        >
          <span className="glyph">≡</span>
          Activities
        </button>
        <button
          className={`tab ${route.name === "settings" ? "on" : ""}`}
          onClick={() => go("settings")}
        >
          <span className="glyph">⚙</span>
          Settings
        </button>
      </nav>
    </>
  );
}
