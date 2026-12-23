import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import { authenticate, ApiError, localhostLoginUrl, type Profile } from "./api";
import { Login, Logo } from "./common";
import { Dashboard } from "./Dashboard";
import { ShareView } from "./ShareView";
import "./styles.css";

const launch = new URLSearchParams(location.hash.slice(1));
const launchToken = launch.get("token");
const tgWebAppData = launch.get("tgWebAppData");
const setup = launch.get("setup") === "1";
const cleanPath = location.pathname.replace(/\/$/, "");
const loginPath = cleanPath.endsWith("/login");
const sharePath = cleanPath.endsWith("/share");

function App() {
  const [token, setToken] = useState(launchToken);
  const showLoginFirst = Boolean(launchToken) || loginPath;
  const [user, setUser] = useState<Profile | null>(null),
    [ready, setReady] = useState(showLoginFirst),
    [signingIn, setSigningIn] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    const expire = () => {
      setUser(null);
      setError("You’re signed out. Sign in again to open your library.");
    };
    window.addEventListener("session-expired", expire);
    if (!showLoginFirst) {
      authenticate()
        .then(setUser)
        .catch(async (e) => {
          if (e instanceof ApiError && e.status === 401 && tgWebAppData) {
            try {
              setUser(await authenticate("/auth/telegram", { init_data: tgWebAppData }));
              return;
            } catch (tgError) {
              if (!(tgError instanceof ApiError && tgError.status === 401)) setError(tgError instanceof Error ? tgError.message : "");
              return;
            }
          }
          if (!(e instanceof ApiError && e.status === 401)) setError(e.message);
        })
        .finally(() => setReady(true));
    }
    return () => window.removeEventListener("session-expired", expire);
  }, [showLoginFirst]);

  async function signIn(username = "", password = "") {
    setSigningIn(true);
    setError("");
    try {
      const profile = token
        ? await authenticate(setup ? "/auth/setup" : "/auth/exchange", setup ? { token, username, password } : { token })
        : await authenticate("/auth/login", { username, password });
      const home = loginPath ? location.pathname.replace(/login\/?$/, "") : location.pathname;
      history.replaceState(null, "", home + location.search);
      setToken(null);
      setUser(profile);
    } catch (e) {
      if (token && e instanceof ApiError && e.status === 401) {
        history.replaceState(null, "", location.pathname + location.search);
        setToken(null);
      }
      setError(e instanceof Error ? e.message : "Could not sign in. Try again.");
    } finally {
      setSigningIn(false);
    }
  }
  if (!ready)
    return (
      <main className="login" role="status">
        <Logo />
        <p>Opening your library…</p>
      </main>
    );
  return user ? (
    <Dashboard
      user={user}
      logout={() => {
        setError("");
        setUser(null);
      }}
    />
  ) : (
    <Login
      error={error}
      signIn={signIn}
      onAuthenticated={(profile) => {
        const home = loginPath ? location.pathname.replace(/login\/?$/, "") : location.pathname;
        history.replaceState(null, "", home + location.search);
        setToken(null);
        setError("");
        setUser(profile);
      }}
      mode={token ? (setup ? "setup" : "demo") : "login"}
      signingIn={signingIn}
    />
  );
}
const dashboardUrl = localhostLoginUrl(window.location.href);
if (dashboardUrl) window.location.replace(dashboardUrl);
else {
  if (launch.has("tgWebAppData") && !launchToken)
    history.replaceState(null, "", location.pathname + location.search);
  createRoot(document.getElementById("root")!).render(
    sharePath ? <ShareView /> : <App />,
  );
}
