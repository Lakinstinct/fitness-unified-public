import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";

import App from "./App";
import { api, refreshSession, setAccessToken, type Me } from "./lib/api";
import "./styles.css";

function Root() {
  const [user, setUser] = useState<Me | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    (async () => {
      // A reload restores the session from the httpOnly refresh cookie; with no
      // cookie this is a no-op and the sign-in screen shows.
      if (await refreshSession()) {
        try {
          setUser(await api<Me>("/auth/me"));
        } catch {
          setAccessToken(null);
        }
      }
      setReady(true);
    })();
  }, []);

  if (!ready) return <div className="page" />;
  return <App user={user} setUser={setUser} />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
  </StrictMode>,
);
