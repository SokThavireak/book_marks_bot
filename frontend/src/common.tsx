import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Bookmark as Mark, X, Send, Mail } from "lucide-react";
import {
  api,
  ApiError,
  authenticate,
  type AuthConfig,
  type EmailVerificationState,
  type Profile,
} from "./api";
import { GoogleSignInButton } from "./GoogleSignInButton";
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
export function Login({
  error,
  signIn,
  onAuthenticated,
  mode,
  signingIn,
}: {
  error: string;
  signIn: (username?: string, password?: string) => void;
  onAuthenticated?: (user: Profile) => void;
  mode: "login" | "setup" | "demo";
  signingIn: boolean;
}) {
  const [formError, setFormError] = useState("");
  const [showSignUp, setShowSignUp] = useState(false);
  const [emailMode, setEmailMode] = useState(false);
  const [emailInput, setEmailInput] = useState("");
  const [emailPass, setEmailPass] = useState("");
  const [emailConfirm, setEmailConfirm] = useState("");
  const [verification, setVerification] =
    useState<EmailVerificationState | null>(null);
  const [codeInput, setCodeInput] = useState("");
  const [changingEmail, setChangingEmail] = useState(false);
  const [newEmailInput, setNewEmailInput] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [busy, setBusy] = useState(false);
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [googleConflict, setGoogleConflict] = useState<{
    link_token: string;
    masked_email: string;
    has_password: boolean;
  } | null>(null);
  const [conflictPassword, setConflictPassword] = useState("");
  const [lang, setLang] = useState<Lang>(getSavedLang);

  useEffect(() => {
    if (mode !== "login") return;
    api<AuthConfig>("/auth/config")
      .then(setConfig)
      .catch(() => setConfig(null));
  }, [mode]);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setInterval(() => {
      setCooldown((n) => (n > 1 ? n - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [cooldown]);

  const botUsername = (
    config?.bot_username ||
    import.meta.env.VITE_TELEGRAM_BOT_USERNAME ||
    ""
  ).trim();
  const botLink =
    botUsername && /^[a-z0-9_]{5,32}$/i.test(botUsername)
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

  async function startEmailSignup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (emailPass !== emailConfirm) {
      setFormError("The passwords do not match.");
      return;
    }
    setBusy(true);
    setFormError("");
    try {
      const res = await api<EmailVerificationState>("/auth/email/start", "POST", {
        email: emailInput.trim(),
        password: emailPass,
      });
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      if (res.delivery_failed && res.detail) setFormError(res.detail);
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function verifyEmailSignup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!verification) return;
    setBusy(true);
    setFormError("");
    try {
      const user = await authenticate("/auth/email/verify", {
        attempt_token: verification.attempt_token,
        code: codeInput.trim(),
      });
      onAuthenticated?.(user);
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function resendEmailCode() {
    if (!verification) return;
    setBusy(true);
    setFormError("");
    try {
      const res = await api<EmailVerificationState>("/auth/email/resend", "POST", {
        attempt_token: verification.attempt_token,
      });
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      if (res.delivery_failed && res.detail) setFormError(res.detail);
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function changeSignupEmail() {
    if (!verification) return;
    setBusy(true);
    setFormError("");
    try {
      const res = await api<EmailVerificationState>("/auth/email/change", "POST", {
        attempt_token: verification.attempt_token,
        email: newEmailInput.trim(),
      });
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      setChangingEmail(false);
      setNewEmailInput("");
      setCodeInput("");
      if (res.delivery_failed && res.detail) setFormError(res.detail);
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function handleGoogleCredential(credential: string) {
    setBusy(true);
    setFormError("");
    try {
      const user = await authenticate("/auth/google", { credential });
      onAuthenticated?.(user);
    } catch (e) {
      if (e instanceof ApiError && e.status === 409 && e.body?.link_required) {
        setGoogleConflict({
          link_token: String(e.body.link_token ?? ""),
          masked_email: String(e.body.masked_email ?? ""),
          has_password: Boolean(e.body.has_password),
        });
        setFormError("");
      } else {
        setFormError((e as Error).message);
      }
    } finally {
      setBusy(false);
    }
  }

  async function confirmGoogleConflict(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!googleConflict) return;
    setBusy(true);
    setFormError("");
    try {
      const user = await authenticate("/auth/google/confirm-link", {
        link_token: googleConflict.link_token,
        password: conflictPassword,
      });
      setGoogleConflict(null);
      setConflictPassword("");
      onAuthenticated?.(user);
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setBusy(false);
    }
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
        <h1>
          {mode === "setup"
            ? tr(lang, "createAccountTitle")
            : emailMode
              ? "Sign up with email"
              : googleConflict
                ? "Confirm linking Google"
                : tr(lang, "signInTitle")}
        </h1>
        {mode === "demo" ? (
          <>
            <p>Open the sample bookmark library.</p>
            <button
              className="primary loginTelegram"
              onClick={() => signIn()}
              disabled={signingIn}
            >
              {signingIn ? "Opening…" : "Sign in"}
            </button>
          </>
        ) : googleConflict ? (
          <form className="stack loginForm" onSubmit={confirmGoogleConflict}>
            <p>
              An account with <strong>{googleConflict.masked_email}</strong>{" "}
              already exists. Enter your existing password to confirm linking
              Google.
            </p>
            {googleConflict.has_password && (
              <label>
                Existing account password
                <input
                  type="password"
                  autoComplete="current-password"
                  value={conflictPassword}
                  onChange={(e) => setConflictPassword(e.target.value)}
                  required
                />
              </label>
            )}
            <button type="submit" className="primary" disabled={busy}>
              {busy ? "Confirming…" : "Confirm & link Google"}
            </button>
            <button
              type="button"
              className="signUpButton"
              onClick={() => {
                setGoogleConflict(null);
                setConflictPassword("");
                setFormError("");
              }}
            >
              Back to sign in
            </button>
          </form>
        ) : emailMode ? (
          verification ? (
            <form className="stack loginForm" onSubmit={verifyEmailSignup}>
              <p>
                Enter the 6-digit code sent to{" "}
                <strong>{verification.masked_email}</strong>. Expires in{" "}
                {verification.expires_in_minutes} minutes.
              </p>
              <label>
                Verification code
                <input
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  value={codeInput}
                  onChange={(e) =>
                    setCodeInput(e.target.value.replace(/\D/g, "").slice(0, 6))
                  }
                  placeholder="012345"
                  required
                />
              </label>
              <button
                type="submit"
                className="primary"
                disabled={busy || codeInput.length !== 6 || verification.delivery_failed}
              >
                {busy ? "Verifying…" : "Verify & create account"}
              </button>
              <div className="parityChipRow">
                <button
                  type="button"
                  className="parityChip"
                  disabled={busy || cooldown > 0}
                  onClick={() => void resendEmailCode()}
                >
                  {verification.delivery_failed
                    ? "Retry sending code"
                    : cooldown > 0
                      ? `Resend code (${cooldown}s)`
                      : "Resend code"}
                </button>
                <button
                  type="button"
                  className="parityChip"
                  onClick={() => setChangingEmail(!changingEmail)}
                >
                  Change email
                </button>
              </div>
              {changingEmail && (
                <div className="stack">
                  <label>
                    New email address
                    <input
                      type="email"
                      value={newEmailInput}
                      onChange={(e) => setNewEmailInput(e.target.value)}
                      placeholder="you@example.com"
                    />
                  </label>
                  <button
                    type="button"
                    className="parityChip"
                    disabled={busy}
                    onClick={() => void changeSignupEmail()}
                  >
                    Send code to new email
                  </button>
                </div>
              )}
              <button
                type="button"
                className="signUpButton"
                onClick={() => {
                  setEmailMode(false);
                  setVerification(null);
                  setFormError("");
                }}
              >
                Back to sign in
              </button>
            </form>
          ) : (
            <form className="stack loginForm" onSubmit={startEmailSignup}>
              <label>
                Email
                <input
                  type="email"
                  autoComplete="email"
                  value={emailInput}
                  onChange={(e) => setEmailInput(e.target.value)}
                  required
                />
              </label>
              <label>
                Password
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
                  value={emailPass}
                  onChange={(e) => setEmailPass(e.target.value)}
                  required
                />
              </label>
              <label>
                Confirm password
                <input
                  type="password"
                  autoComplete="new-password"
                  minLength={12}
                  maxLength={128}
                  value={emailConfirm}
                  onChange={(e) => setEmailConfirm(e.target.value)}
                  required
                />
              </label>
              <small>Use at least 12 characters. A 6-digit code will be sent to your email.</small>
              <button type="submit" className="primary" disabled={busy}>
                {busy ? "Sending code…" : "Send verification code"}
              </button>
              <button
                type="button"
                className="signUpButton"
                onClick={() => {
                  setEmailMode(false);
                  setFormError("");
                }}
              >
                Back to sign in
              </button>
            </form>
          )
        ) : (
          <>
            {mode === "setup" && (
              <p>Set up sign-in for the Telegram account that requested this link.</p>
            )}
            <form
              className="stack loginForm"
              onSubmit={submit}
              onChange={() => setFormError("")}
            >
              <label>
                {mode === "setup" ? tr(lang, "username") : "Email or username"}
                <input
                  name="username"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  pattern={mode === "setup" ? "[A-Za-z0-9_]{3,32}" : undefined}
                  minLength={3}
                  maxLength={mode === "setup" ? 32 : 254}
                  required
                />
              </label>
              <label>
                {tr(lang, "password")}
                <input
                  name="password"
                  type="password"
                  autoComplete={mode === "setup" ? "new-password" : "current-password"}
                  minLength={mode === "setup" ? 12 : undefined}
                  maxLength={128}
                  required
                />
              </label>
              {mode === "setup" && (
                <label>
                  {tr(lang, "confirmPassword")}
                  <input
                    name="confirmPassword"
                    type="password"
                    autoComplete="new-password"
                    maxLength={128}
                    required
                  />
                </label>
              )}
              {mode === "setup" && <small>Use at least 12 characters.</small>}
              <button type="submit" className="primary" disabled={signingIn}>
                {signingIn
                  ? tr(lang, "signingIn")
                  : mode === "setup"
                    ? tr(lang, "createAccount")
                    : tr(lang, "signIn")}
              </button>
            </form>
            {mode === "login" && config?.google_auth_enabled && config.google_client_id && (
              <div style={{ width: "100%", display: "flex", justifyContent: "center", marginTop: 10 }}>
                <GoogleSignInButton
                  clientId={config.google_client_id}
                  text="continue_with"
                  onCredential={(cred) => void handleGoogleCredential(cred)}
                />
              </div>
            )}
            {mode === "login" && (
              <div className="loginSignUp">
                {config?.email_auth_enabled && (
                  <button
                    type="button"
                    className="parityChip"
                    style={{ width: "100%", justifyContent: "center", marginBottom: 8 }}
                    onClick={() => {
                      setEmailMode(true);
                      setFormError("");
                    }}
                  >
                    <Mail size={14} aria-hidden="true" /> Sign up with email
                  </button>
                )}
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
                  <p>
                    Send <code>/create_account</code> to the Smart Bookmark bot in Telegram,
                    then tap <strong>Create account</strong> in its reply.
                  </p>
                  {botLink && (
                    <p>
                      <a className="loginSetupLink" href={botLink}>
                        Open Telegram bot
                      </a>
                    </p>
                  )}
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
