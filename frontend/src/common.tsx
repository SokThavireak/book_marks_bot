import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Bookmark as Mark, X, Send } from "lucide-react";
import { getSavedLang, LANGUAGES, saveLang, tr, type Lang } from "./i18n";

export function Logo() {
  return (
    <span className="logo">
      <span>
        <Mark size={22} fill="white" strokeWidth={2} />
      </span>
      Smart Bookmark
    </span>
  );
}
export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current;
    el?.showModal();
    return () => el?.close();
  }, []);
  return (
    <dialog ref={ref} onCancel={close} aria-label={title}>
      <div className="dialogHead">
        <h2>{title}</h2>
        <button className="icon" onClick={close} aria-label="Close dialog">
          <X />
        </button>
      </div>
      {children}
    </dialog>
  );
}
export function useDebounce(value: string) {
  const [result, setResult] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setResult(value), 260);
    return () => clearTimeout(timer);
  }, [value]);
  return result;
}
export function Login({ error, signIn, mode, signingIn }: {
  error: string;
  signIn: (username?: string, password?: string) => void;
  mode: "login" | "setup" | "demo";
  signingIn: boolean;
}) {
  const [formError, setFormError] = useState("");
  const [showSignUp, setShowSignUp] = useState(false);
  const [lang, setLang] = useState<Lang>(getSavedLang);
  const botUsername = import.meta.env.VITE_TELEGRAM_BOT_USERNAME?.trim();
  const botLink = botUsername && /^[a-z0-9_]{5,32}$/i.test(botUsername)
    ? `https://t.me/${botUsername}?start=create_account`
    : undefined;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const username = String(form.get("username") ?? "");
    const password = String(form.get("password") ?? "");
    if (mode === "setup" && password !== form.get("confirmPassword")) {
      setFormError("The passwords do not match.");
      return;
    }
    setFormError("");
    signIn(username, password);
  }

  return (
    <main className="login">
      <Logo />
      <section className="loginCard">
        <div style={{ display: "flex", justifyContent: "flex-end", width: "100%" }}>
          <select
            className="langSelect"
            aria-label={tr(lang, "language")}
            value={lang}
            onChange={(e) => {
              const next = e.target.value as Lang;
              setLang(next);
              saveLang(next);
            }}
          >
            {LANGUAGES.map((item) => (
              <option key={item.code} value={item.code}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
        <span className="telegram">
          <Send size={36} />
        </span>
        <h1>{mode === "setup" ? tr(lang, "createAccountTitle") : tr(lang, "signInTitle")}</h1>
        {mode === "demo" ? (
          <>
            <p>Open the sample bookmark library.</p>
            <button className="primary loginTelegram" onClick={() => signIn()} disabled={signingIn}>
              {signingIn ? "Opening…" : "Sign in"}
            </button>
          </>
        ) : (
          <>
            {mode === "setup" && <p>Set up sign-in for the Telegram account that requested this link.</p>}
            <form className="stack loginForm" onSubmit={submit} onChange={() => setFormError("")}>
              <label>{tr(lang, "username")}
                <input name="username" autoComplete="username" autoCapitalize="none" spellCheck={false}
                  pattern="[A-Za-z0-9_]{3,32}" maxLength={32} required />
              </label>
              <label>{tr(lang, "password")}
                <input name="password" type="password" autoComplete={mode === "setup" ? "new-password" : "current-password"}
                  minLength={mode === "setup" ? 12 : undefined} maxLength={128} required />
              </label>
              {mode === "setup" && (
                <label>{tr(lang, "confirmPassword")}
                  <input name="confirmPassword" type="password" autoComplete="new-password" maxLength={128} required />
                </label>
              )}
              {mode === "setup" && <small>Use at least 12 characters.</small>}
              <button type="submit" className="primary" disabled={signingIn}>
                {signingIn ? tr(lang, "signingIn") : mode === "setup" ? tr(lang, "createAccount") : tr(lang, "signIn")}
              </button>
            </form>
            {mode === "login" && (
              <div className="loginSignUp">
                <button
                  type="button"
                  className="signUpButton"
                  aria-expanded={showSignUp}
                  aria-controls="signup-instructions"
                  onClick={() => setShowSignUp(!showSignUp)}
                >
                  {tr(lang, "signUp")}
                </button>
                <div id="signup-instructions" hidden={!showSignUp}>
                  <p>Send <code>/create_account</code> to the Smart Bookmark bot in Telegram, then tap <strong>Create account</strong> in its reply.</p>
                  {botLink && <p><a className="loginSetupLink" href={botLink}>Open Telegram bot</a></p>}
                </div>
              </div>
            )}
          </>
        )}
        {(formError || error) && (
          <p role="alert" className="error">
            {formError || error}
          </p>
        )}
      </section>
    </main>
  );
}
