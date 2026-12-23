import { useEffect, useState } from "react";
import { ArrowLeft, Check, Copy, ExternalLink, Send } from "lucide-react";
import { shareBotDeepLink, type SharedBundle } from "./api";
import { Logo } from "./common";

const envBotUsername =
  (import.meta.env.VITE_TELEGRAM_BOT_USERNAME as string | undefined) ||
  "ThavireakBookmarkBot";

export function ShareView() {
  const [token, setToken] = useState(() => window.location.hash.slice(1).trim());

  useEffect(() => {
    const syncHash = () => setToken(window.location.hash.slice(1).trim());
    window.addEventListener("hashchange", syncHash);
    return () => window.removeEventListener("hashchange", syncHash);
  }, []);

  return <ShareViewContent key={token} token={token} />;
}

function ShareViewContent({ token }: { token: string }) {
  const [bundle, setBundle] = useState<SharedBundle | null>(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [error, setError] = useState(
    token ? "" : "This shared link is missing its token.",
  );
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);

  useEffect(() => {
    if (!token) return;
    const controller = new AbortController();
    fetch("/api/v1/shares/lookup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token }),
      cache: "no-store",
      signal: controller.signal,
    })
      .then(async (res) => {
        if (!res.ok) {
          const data = await res.json().catch(() => ({}));
          throw new Error(
            typeof data.detail === "string"
              ? data.detail
              : "This shared link is unavailable or has expired.",
          );
        }
        return res.json() as Promise<SharedBundle>;
      })
      .then((data) => {
        setBundle(data);
        setError("");
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setError(
            err instanceof Error
              ? err.message
              : "This shared link is unavailable or has expired.",
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [token]);

  async function copyUrl(url: string, index: number) {
    try {
      await navigator.clipboard.writeText(url);
      setCopiedIndex(index);
      window.setTimeout(
        () => setCopiedIndex((cur) => (cur === index ? null : cur)),
        2000,
      );
    } catch {
      // Fallback if clipboard is unavailable
      window.prompt("Copy this link:", url);
    }
  }

  function goBack() {
    if (window.history.length > 1) {
      window.history.back();
    } else {
      window.location.assign("/");
    }
  }

  const deepLink = shareBotDeepLink(
    bundle?.bot_username || envBotUsername,
    token,
  );

  return (
    <main className="sharePage">
      <div className="shareContainer">
        <header className="shareHeader">
          <div className="shareBrand">
            <Logo />
          </div>
          <div className="shareActions">
            <button type="button" className="shareBtn" onClick={goBack}>
              <ArrowLeft size={15} aria-hidden="true" />
              <span>Back</span>
            </button>
            {bundle && deepLink && (
              <a
                href={deepLink}
                target="_blank"
                rel="noreferrer"
                className="shareBtn sharePrimary"
              >
                <Send size={15} aria-hidden="true" />
                <span>Save via bot</span>
              </a>
            )}
          </div>
        </header>

        {loading && (
          <section className="shareCard" role="status">
            <p className="shareMuted">Loading shared bookmarks…</p>
          </section>
        )}

        {!loading && error && (
          <section className="shareCard" role="alert">
            <h1>Shared link unavailable</h1>
            <p className="shareMuted">{error}</p>
            <button type="button" className="shareBtn" onClick={goBack}>
              <ArrowLeft size={15} aria-hidden="true" />
              <span>Back</span>
            </button>
          </section>
        )}

        {!loading && bundle && (
          <section className="shareCard" aria-label="Shared bookmarks">
            <div className="shareIntro">
              <h1>Shared bookmarks ({bundle.items.length})</h1>
              <p className="shareMuted">
                Expires {new Date(bundle.expires_at).toLocaleDateString()}.
                {!deepLink &&
                  " Paste this page URL in your private Telegram bot chat to save links to your bookmarks."}
              </p>
            </div>
            <ul className="shareList">
              {bundle.items.map((item, index) => (
                <li key={`${item.url}-${index}`} className="shareItem">
                  <div className="shareItemBody">
                    <a
                      href={item.url}
                      target="_blank"
                      rel="noreferrer"
                      className="shareItemTitle"
                    >
                      <span>{item.title}</span>
                      <ExternalLink size={13} aria-hidden="true" />
                    </a>
                    <span className="shareItemUrl">{item.url}</span>
                    {item.note && <p className="shareItemNote">{item.note}</p>}
                  </div>
                  <button
                    type="button"
                    className="shareCopyBtn"
                    aria-label={`Copy link for ${item.title}`}
                    onClick={() => void copyUrl(item.url, index)}
                  >
                    {copiedIndex === index ? (
                      <>
                        <Check size={14} aria-hidden="true" />
                        <span>Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy size={14} aria-hidden="true" />
                        <span>Copy</span>
                      </>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </main>
  );
}
