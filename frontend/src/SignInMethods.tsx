import { useEffect, useState } from "react";
import { Check, Copy, ExternalLink, Mail, Send, ShieldCheck } from "lucide-react";
import {
  api,
  type AccountMethods,
  type AuthConfig,
  type EmailVerificationState,
  type TelegramLinkInfo,
} from "./api";
import { GoogleSignInButton } from "./GoogleSignInButton";

export function SignInMethods({
  onNotify,
}: {
  onNotify: (msg: string) => void;
}) {
  const [methods, setMethods] = useState<AccountMethods | null>(null);
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Email linking state
  const [addingEmail, setAddingEmail] = useState(false);
  const [emailInput, setEmailInput] = useState("");
  const [passwordInput, setPasswordInput] = useState("");
  const [verification, setVerification] =
    useState<EmailVerificationState | null>(null);
  const [codeInput, setCodeInput] = useState("");
  const [changingEmail, setChangingEmail] = useState(false);
  const [newEmailInput, setNewEmailInput] = useState("");
  const [cooldown, setCooldown] = useState(0);

  // Telegram linking state
  const [tgLink, setTgLink] = useState<TelegramLinkInfo | null>(null);
  const [copiedCmd, setCopiedCmd] = useState(false);

  async function load() {
    try {
      const [m, c] = await Promise.all([
        api<AccountMethods>("/account/methods"),
        api<AuthConfig>("/auth/config"),
      ]);
      setMethods(m);
      setConfig(c);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setInterval(() => {
      setCooldown((n) => (n > 1 ? n - 1 : 0));
    }, 1000);
    return () => window.clearInterval(id);
  }, [cooldown]);

  async function startLinkEmail() {
    setBusy(true);
    setError("");
    try {
      const res = await api<EmailVerificationState>(
        "/account/link/email/start",
        "POST",
        {
          email: emailInput.trim(),
          password: passwordInput || null,
        },
      );
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      if (res.delivery_failed && res.detail) setError(res.detail);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function resendLinkCode() {
    if (!verification) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<EmailVerificationState>(
        "/account/link/email/resend",
        "POST",
        { attempt_token: verification.attempt_token },
      );
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      if (res.delivery_failed && res.detail) setError(res.detail);
      else onNotify("Verification code resent");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function changeLinkEmail() {
    if (!verification) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<EmailVerificationState>(
        "/account/link/email/change",
        "POST",
        {
          attempt_token: verification.attempt_token,
          email: newEmailInput.trim(),
        },
      );
      setVerification(res);
      setCooldown(res.cooldown_seconds);
      setChangingEmail(false);
      setNewEmailInput("");
      setCodeInput("");
      if (res.delivery_failed && res.detail) setError(res.detail);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function verifyLinkCode() {
    if (!verification) return;
    setBusy(true);
    setError("");
    try {
      const updated = await api<AccountMethods>(
        "/account/link/email/verify",
        "POST",
        {
          attempt_token: verification.attempt_token,
          code: codeInput.trim(),
        },
      );
      setMethods(updated);
      setVerification(null);
      setAddingEmail(false);
      setCodeInput("");
      setPasswordInput("");
      onNotify("Email connected to your account");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function connectGoogle(credential: string) {
    setBusy(true);
    setError("");
    try {
      const updated = await api<AccountMethods>("/account/link/google", "POST", {
        credential,
      });
      setMethods(updated);
      onNotify("Google account connected");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function connectTelegram() {
    setBusy(true);
    setError("");
    try {
      const info = await api<TelegramLinkInfo>("/account/link/telegram", "POST");
      setTgLink(info);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  if (!methods) return null;

  return (
    <section className="parityBox" aria-label="Sign-in methods">
      <div className="parityRowBetween">
        <strong>
          <ShieldCheck size={14} aria-hidden="true" /> Sign-in methods
        </strong>
      </div>

      {/* Email & Password */}
      <div className="parityListItem parityCol">
        <div className="parityRowBetween">
          <div>
            <strong>
              <Mail size={13} aria-hidden="true" /> Email &amp; password
            </strong>
            <p className="parityMuted">
              {methods.has_email_password && methods.email
                ? `Connected: ${methods.email}`
                : "Not connected"}
            </p>
          </div>
          {!methods.has_email_password && config?.email_auth_enabled && !addingEmail && (
            <button
              type="button"
              className="parityChip"
              onClick={() => {
                setEmailInput(methods.email ?? "");
                setAddingEmail(true);
                setError("");
              }}
            >
              Add email and password
            </button>
          )}
        </div>

        {addingEmail && !verification && (
          <div className="stack" style={{ marginTop: 8 }}>
            <label>
              Email address
              <input
                type="email"
                value={emailInput}
                onChange={(e) => setEmailInput(e.target.value)}
                placeholder="you@example.com"
                required
              />
            </label>
            <label>
              Password for email sign-in (min 12 characters)
              <input
                type="password"
                value={passwordInput}
                onChange={(e) => setPasswordInput(e.target.value)}
                minLength={12}
                maxLength={128}
                required
              />
            </label>
            <div className="parityChipRow">
              <button
                type="button"
                className="primary"
                disabled={busy}
                onClick={() => void startLinkEmail()}
              >
                {busy ? "Sending…" : "Send verification code"}
              </button>
              <button
                type="button"
                className="parityChip"
                onClick={() => setAddingEmail(false)}
              >
                Cancel
              </button>
            </div>
          </div>
        )}

        {verification && (
          <div className="stack" style={{ marginTop: 8 }}>
            <p className="parityMuted">
              Enter the 6-digit code sent to{" "}
              <strong>{verification.masked_email}</strong> (expires in{" "}
              {verification.expires_in_minutes} min).
            </p>
            <label>
              6-digit verification code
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
              />
            </label>
            <div className="parityChipRow">
              <button
                type="button"
                className="primary"
                disabled={busy || codeInput.length !== 6 || verification.delivery_failed}
                onClick={() => void verifyLinkCode()}
              >
                Verify email
              </button>
              <button
                type="button"
                className="parityChip"
                disabled={busy || cooldown > 0}
                onClick={() => void resendLinkCode()}
              >
                {verification.delivery_failed
                  ? "Retry sending code"
                  : cooldown > 0
                    ? `Resend (${cooldown}s)`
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
                <input
                  type="email"
                  value={newEmailInput}
                  onChange={(e) => setNewEmailInput(e.target.value)}
                  placeholder="new-email@example.com"
                />
                <button
                  type="button"
                  className="parityChip"
                  disabled={busy}
                  onClick={() => void changeLinkEmail()}
                >
                  Send code to new email
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Google */}
      <div className="parityListItem parityCol">
        <div className="parityRowBetween">
          <div>
            <strong>Google</strong>
            <p className="parityMuted">
              {methods.google_connected
                ? `Connected: ${methods.google_email || "Google account"}`
                : "Not connected"}
            </p>
          </div>
        </div>
        {!methods.google_connected &&
          config?.google_auth_enabled &&
          config.google_client_id && (
            <div style={{ marginTop: 6 }}>
              <GoogleSignInButton
                clientId={config.google_client_id}
                text="continue_with"
                onCredential={(cred) => void connectGoogle(cred)}
              />
            </div>
          )}
      </div>

      {/* Telegram */}
      <div className="parityListItem parityCol">
        <div className="parityRowBetween">
          <div>
            <strong>
              <Send size={13} aria-hidden="true" /> Telegram
            </strong>
            <p className="parityMuted">
              {methods.telegram_connected
                ? `Connected${methods.telegram_username ? ` (@${methods.telegram_username})` : ""}`
                : "Not connected"}
            </p>
          </div>
          {!methods.telegram_connected && !tgLink && (
            <button
              type="button"
              className="parityChip"
              disabled={busy}
              onClick={() => void connectTelegram()}
            >
              Connect Telegram
            </button>
          )}
        </div>
        {tgLink && (
          <div className="stack" style={{ marginTop: 6 }}>
            <p className="parityMuted">
              Open Telegram within {tgLink.expires_in_minutes} minutes and tap{" "}
              <strong>Confirm connect</strong> in the bot.
            </p>
            <div className="parityChipRow">
              <a
                href={tgLink.bot_link}
                target="_blank"
                rel="noreferrer"
                className="parityChip"
              >
                <ExternalLink size={13} /> Open Telegram bot
              </a>
              <button
                type="button"
                className="parityChip"
                onClick={() => {
                  void navigator.clipboard
                    ?.writeText(tgLink.bot_command)
                    .then(() => {
                      setCopiedCmd(true);
                      window.setTimeout(() => setCopiedCmd(false), 2000);
                    });
                }}
              >
                {copiedCmd ? <Check size={13} /> : <Copy size={13} />}{" "}
                {copiedCmd ? "Copied command" : "Copy /link command"}
              </button>
            </div>
          </div>
        )}
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
