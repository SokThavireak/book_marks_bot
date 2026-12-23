import { useEffect, useState } from "react";
import {
  Check,
  Clock,
  Copy,
  ExternalLink,
  Link2,
  Trash2,
} from "lucide-react";
import {
  api,
  ApiError,
  type BatchSaveResult,
  type Bookmark,
  type Category,
  type ManagedShareLink,
  type PendingTopicReview,
  type ReminderPreview,
  type SharePreviewResult,
  type UpcomingReminder,
} from "./api";
import { Dialog } from "./common";

const TIMEZONE_PRESETS = [
  { value: "UTC+07:00", label: "Phnom Penh / Bangkok (UTC+7)" },
  { value: "UTC+08:00", label: "Singapore / Beijing (UTC+8)" },
  { value: "UTC", label: "UTC / London (UTC+0)" },
  { value: "America/New_York", label: "New York (America/New_York)" },
  { value: "America/Los_Angeles", label: "Los Angeles (America/Los_Angeles)" },
];

export function ReminderDialog({
  bookmark,
  timezone,
  upcoming,
  onTimezoneSaved,
  onChanged,
  onSelectBookmark,
  close,
}: {
  bookmark: Bookmark | null;
  timezone: string | null;
  upcoming: UpcomingReminder[];
  onTimezoneSaved: (tz: string) => void;
  onChanged: (msg: string) => void;
  onSelectBookmark: (item: Pick<Bookmark, "id" | "title" | "url"> | null) => void;
  close: () => void;
}) {
  const [tzInput, setTzInput] = useState(timezone || "UTC+07:00");
  const [editingTz, setEditingTz] = useState(!timezone);
  const [mode, setMode] = useState<"quick" | "countdown" | "datetime">("quick");
  const [years, setYears] = useState(0);
  const [months, setMonths] = useState(0);
  const [days, setDays] = useState(0);
  const [hours, setHours] = useState(0);
  const [minutes, setMinutes] = useState(0);
  const [dateStr, setDateStr] = useState(() => {
    const d = new Date(Date.now() + 86400000);
    return d.toISOString().slice(0, 10);
  });
  const [timeStr, setTimeStr] = useState("09:00");
  const [fold, setFold] = useState(0);
  const [preview, setPreview] = useState<ReminderPreview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const existing = bookmark
    ? upcoming.find((r) => r.bookmark_id === bookmark.id)
    : undefined;

  async function saveTimezone(nextTz: string) {
    setBusy(true);
    setError("");
    try {
      const res = await api<{ timezone: string }>("/account/timezone", "PATCH", {
        timezone: nextTz,
      });
      onTimezoneSaved(res.timezone);
      setTzInput(res.timezone);
      setEditingTz(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function requestPreview(payload: Record<string, unknown>) {
    setBusy(true);
    setError("");
    setPreview(null);
    try {
      const res = await api<ReminderPreview>(
        "/reminders/preview",
        "POST",
        payload,
      );
      setPreview(res);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function previewDateTime(nextFold = fold) {
    const [y, m, d] = dateStr.split("-").map(Number);
    const [h, n] = timeStr.split(":").map(Number);
    if (!y || !m || !d || Number.isNaN(h) || Number.isNaN(n)) {
      setError("Choose a valid date and time.");
      return;
    }
    void requestPreview({
      mode: "datetime",
      year: y,
      month: m,
      day: d,
      hour: h,
      minute: n,
      fold: nextFold,
    });
  }

  async function confirmReminder() {
    if (!bookmark || !preview) return;
    setBusy(true);
    setError("");
    try {
      await api("/reminders", "POST", {
        bookmark_id: bookmark.id,
        epoch: preview.epoch,
      });
      onChanged(`Reminder set for ${preview.local_time}`);
      close();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function cancelReminder(bookmarkId: number) {
    setBusy(true);
    setError("");
    try {
      await api(`/reminders/${bookmarkId}`, "DELETE");
      setPreview(null);
      onChanged("Reminder cancelled");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      title={bookmark ? `Remind me · ${bookmark.title.slice(0, 48)}` : "Upcoming reminders"}
      close={close}
    >
      <div className="stack">
        {editingTz ? (
          <div className="parityBox">
            <strong>Set your timezone</strong>
            <p className="parityMuted">
              Reminders use your saved timezone across Telegram and the dashboard.
            </p>
            <div className="parityChipRow">
              {TIMEZONE_PRESETS.map((preset) => (
                <button
                  key={preset.value}
                  type="button"
                  className="parityChip"
                  disabled={busy}
                  onClick={() => void saveTimezone(preset.value)}
                >
                  {preset.label}
                </button>
              ))}
            </div>
            <label>
              Custom timezone (IANA or UTC offset)
              <input
                value={tzInput}
                onChange={(e) => setTzInput(e.target.value)}
                placeholder="Asia/Phnom_Penh or UTC+7"
              />
            </label>
            <div className="actions">
              {timezone && (
                <button type="button" onClick={() => setEditingTz(false)}>
                  Cancel
                </button>
              )}
              <button
                type="button"
                className="primary"
                disabled={busy}
                onClick={() => void saveTimezone(tzInput)}
              >
                Save timezone
              </button>
            </div>
          </div>
        ) : (
          <div className="parityRowBetween">
            <span className="parityMuted">Timezone: {timezone}</span>
            <button
              type="button"
              className="parityLinkBtn"
              onClick={() => setEditingTz(true)}
            >
              Change timezone
            </button>
          </div>
        )}

        {bookmark && !editingTz && (
          <>
            {existing && (
              <div className="parityBox">
                <div className="parityRowBetween">
                  <span>
                    <Clock size={14} aria-hidden="true" /> Scheduled:{" "}
                    <strong>{existing.local_time}</strong>
                  </span>
                  <button
                    type="button"
                    className="danger parityLinkBtn"
                    disabled={busy}
                    onClick={() => void cancelReminder(bookmark.id)}
                  >
                    Cancel reminder
                  </button>
                </div>
              </div>
            )}

            <div className="parityTabs" role="tablist" aria-label="Reminder mode">
              <button
                type="button"
                role="tab"
                aria-selected={mode === "quick"}
                className={mode === "quick" ? "selected" : ""}
                onClick={() => {
                  setMode("quick");
                  setPreview(null);
                  setError("");
                }}
              >
                Quick
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "countdown"}
                className={mode === "countdown" ? "selected" : ""}
                onClick={() => {
                  setMode("countdown");
                  setPreview(null);
                  setError("");
                }}
              >
                Countdown
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === "datetime"}
                className={mode === "datetime" ? "selected" : ""}
                onClick={() => {
                  setMode("datetime");
                  setPreview(null);
                  setError("");
                }}
              >
                Date &amp; time
              </button>
            </div>

            {mode === "quick" && (
              <div className="parityChipRow">
                <button
                  type="button"
                  className="parityChip"
                  disabled={busy}
                  onClick={() => void requestPreview({ mode: "1h" })}
                >
                  In 1 hour
                </button>
                <button
                  type="button"
                  className="parityChip"
                  disabled={busy}
                  onClick={() => void requestPreview({ mode: "tm" })}
                >
                  Tomorrow morning (9:00 AM)
                </button>
              </div>
            )}

            {mode === "countdown" && (
              <div className="stack">
                <div className="parityGrid5">
                  <label>
                    Years
                    <input
                      type="number"
                      min={0}
                      max={10}
                      value={years}
                      onChange={(e) => {
                        setYears(Math.max(0, Number(e.target.value) || 0));
                        setPreview(null);
                      }}
                    />
                  </label>
                  <label>
                    Months
                    <input
                      type="number"
                      min={0}
                      max={120}
                      value={months}
                      onChange={(e) => {
                        setMonths(Math.max(0, Number(e.target.value) || 0));
                        setPreview(null);
                      }}
                    />
                  </label>
                  <label>
                    Days
                    <input
                      type="number"
                      min={0}
                      max={3650}
                      value={days}
                      onChange={(e) => {
                        setDays(Math.max(0, Number(e.target.value) || 0));
                        setPreview(null);
                      }}
                    />
                  </label>
                  <label>
                    Hours
                    <input
                      type="number"
                      min={0}
                      max={8760}
                      value={hours}
                      onChange={(e) => {
                        setHours(Math.max(0, Number(e.target.value) || 0));
                        setPreview(null);
                      }}
                    />
                  </label>
                  <label>
                    Minutes
                    <input
                      type="number"
                      min={0}
                      max={525600}
                      value={minutes}
                      onChange={(e) => {
                        setMinutes(Math.max(0, Number(e.target.value) || 0));
                        setPreview(null);
                      }}
                    />
                  </label>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    void requestPreview({
                      mode: "countdown",
                      years,
                      months,
                      days,
                      hours,
                      minutes,
                    })
                  }
                >
                  Preview countdown
                </button>
              </div>
            )}

            {mode === "datetime" && (
              <div className="stack">
                <div className="parityGrid2">
                  <label>
                    Date
                    <input
                      type="date"
                      value={dateStr}
                      onChange={(e) => {
                        setDateStr(e.target.value);
                        setPreview(null);
                      }}
                    />
                  </label>
                  <label>
                    Time
                    <input
                      type="time"
                      value={timeStr}
                      onChange={(e) => {
                        setTimeStr(e.target.value);
                        setPreview(null);
                      }}
                    />
                  </label>
                </div>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => previewDateTime(fold)}
                >
                  Preview date &amp; time
                </button>
              </div>
            )}

            {preview && (
              <div className="parityBox parityConfirmBox">
                <strong>Exact local reminder time</strong>
                <p>{preview.local_time}</p>
                {preview.is_ambiguous && (
                  <div className="parityRowBetween">
                    <span className="parityMuted">
                      Ambiguous DST hour ({preview.offset_label})
                    </span>
                    <button
                      type="button"
                      className="parityLinkBtn"
                      onClick={() => {
                        const next = fold === 0 ? 1 : 0;
                        setFold(next);
                        previewDateTime(next);
                      }}
                    >
                      Use {fold === 0 ? "2nd" : "1st"} occurrence
                    </button>
                  </div>
                )}
                <div className="actions">
                  <button type="button" onClick={() => setPreview(null)}>
                    Clear
                  </button>
                  <button
                    type="button"
                    className="primary"
                    disabled={busy}
                    onClick={() => void confirmReminder()}
                  >
                    Confirm reminder
                  </button>
                </div>
              </div>
            )}
          </>
        )}

        {!bookmark && (
          <div className="stack">
            {upcoming.length === 0 ? (
              <p className="parityMuted">
                No upcoming reminders. Click Remind me on any bookmark card to schedule one.
              </p>
            ) : (
              <ul className="parityList">
                {upcoming.map((item) => (
                  <li key={item.id} className="parityListItem">
                    <div className="parityItemMain">
                      <a href={item.url} target="_blank" rel="noreferrer">
                        {item.title}
                      </a>
                      <span className="parityMuted">{item.local_time}</span>
                    </div>
                    <div className="parityItemBtns">
                      <button
                        type="button"
                        onClick={() =>
                          onSelectBookmark({
                            id: item.bookmark_id,
                            title: item.title,
                            url: item.url,
                          })
                        }
                      >
                        Reschedule
                      </button>
                      <button
                        type="button"
                        className="danger"
                        disabled={busy}
                        onClick={() => void cancelReminder(item.bookmark_id)}
                      >
                        Cancel
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
      </div>
    </Dialog>
  );
}

export function BatchSaveDialog({
  categories,
  onSaved,
  close,
}: {
  categories: Category[];
  onSaved: () => void;
  close: () => void;
}) {
  const [text, setText] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [result, setResult] = useState<BatchSaveResult | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!text.trim()) {
      setError("Paste one or more links to save.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await api<BatchSaveResult>("/bookmarks/batch", "POST", {
        text,
        category_id: categoryId ? Number(categoryId) : null,
      });
      setResult(res);
      if (res.counts.saved > 0) onSaved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title="Batch save links" close={close}>
      <div className="stack">
        <label>
          Paste links or text (one or multiple URLs)
          <textarea
            rows={5}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={"https://example.org/article-1\nhttps://example.org/article-2"}
          />
        </label>
        <label>
          Optional folder
          <select
            value={categoryId}
            onChange={(e) => setCategoryId(e.target.value)}
          >
            <option value="">Uncategorized</option>
            {categories
              .filter((c) => !c.site_key)
              .map((c) => (
                <option key={c.id} value={String(c.id)}>
                  {c.name}
                </option>
              ))}
          </select>
        </label>
        {result && (
          <div className="parityBox" role="status">
            <strong>
              {result.counts.saved} saved · {result.counts.existing} already in
              your bookmarks
              {result.counts.failed > 0 ? ` · ${result.counts.failed} failed` : ""}
            </strong>
            {result.share_links.length > 0 && (
              <div className="stack" style={{ marginTop: 8 }}>
                <span className="parityMuted">
                  Recognized shared bundle link (not auto-saved as a wrapper):
                </span>
                {result.share_links.map((sl) => (
                  <a key={sl.token} href={sl.url} className="parityLinkBtn">
                    <Link2 size={14} aria-hidden="true" /> Open shared links
                  </a>
                ))}
              </div>
            )}
            {result.failed.length > 0 && (
              <ul className="parityList" style={{ marginTop: 8 }}>
                {result.failed.map((f, i) => (
                  <li key={i} className="error">
                    {f.url} — {f.reason}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" onClick={close}>
            Close
          </button>
          <button
            type="button"
            className="primary"
            disabled={busy}
            onClick={() => void submit()}
          >
            {busy ? "Saving…" : "Save links"}
          </button>
        </div>
      </div>
    </Dialog>
  );
}

export function ShareSelectedDialog({
  selectedIds,
  onCreated,
  onOpenManage,
  close,
}: {
  selectedIds: number[];
  onCreated: () => void;
  onOpenManage: (created: boolean) => void;
  close: (created: boolean) => void;
}) {
  const [includeNotes, setIncludeNotes] = useState(false);
  const [preview, setPreview] = useState<SharePreviewResult | null>(null);
  const [createdUrl, setCreatedUrl] = useState("");
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadPreview(notes: boolean) {
    setBusy(true);
    setError("");
    try {
      const res = await api<SharePreviewResult>("/shares/preview", "POST", {
        bookmark_ids: selectedIds,
        include_notes: notes,
      });
      setPreview(res);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void loadPreview(includeNotes);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [includeNotes]);

  async function createLink() {
    if (!preview || !preview.items.length) return;
    setBusy(true);
    setError("");
    try {
      const res = await api<{ id: number; share_path: string; expires_at: string }>(
        "/shares",
        "POST",
        {
          bookmark_ids: preview.items.map((it) => it.id),
          include_notes: includeNotes,
          preview_hash: preview.preview_hash,
        },
      );
      setCreatedUrl(window.location.origin + res.share_path);
      onCreated();
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setError(e.message);
        void loadPreview(includeNotes);
      } else {
        setError((e as Error).message);
      }
    } finally {
      setBusy(false);
    }
  }

  async function copyShareUrl() {
    try {
      await navigator.clipboard.writeText(createdUrl);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      window.prompt("Copy share link:", createdUrl);
    }
  }

  return (
    <Dialog title="Share selected links" close={() => close(Boolean(createdUrl))}>
      <div className="stack">
        {createdUrl ? (
          <div className="stack">
            <div className="parityBox parityConfirmBox">
              <strong>14-day share link created</strong>
              <p className="parityMuted">
                Anyone with this link can view these selected bookmarks until it
                expires or you revoke it.
              </p>
              <input readOnly value={createdUrl} aria-label="Generated share link" />
              <div className="parityChipRow" style={{ marginTop: 8 }}>
                <button
                  type="button"
                  className="primary"
                  onClick={() => void copyShareUrl()}
                >
                  {copied ? <Check size={14} /> : <Copy size={14} />}{" "}
                  {copied ? "Copied" : "Copy link"}
                </button>
                <a
                  href={createdUrl}
                  target="_blank"
                  rel="noreferrer"
                  className="parityChip"
                >
                  <ExternalLink size={14} /> Open link
                </a>
                <button
                  type="button"
                  className="parityChip"
                  onClick={() => onOpenManage(true)}
                >
                  Manage shared links
                </button>
              </div>
            </div>
            <div className="actions">
              <button type="button" onClick={() => close(true)}>
                Done
              </button>
            </div>
          </div>
        ) : (
          <>
            <label className="parityCheckbox">
              <input
                type="checkbox"
                checked={includeNotes}
                onChange={(e) => setIncludeNotes(e.target.checked)}
              />
              <span>Include notes (off by default)</span>
            </label>
            {preview && preview.removed_count > 0 && (
              <p className="error">
                {preview.removed_count} unavailable bookmark(s) were removed from
                your selection.
              </p>
            )}
            {preview && preview.items.length > 0 && (
              <ul className="parityList">
                {preview.items.map((item) => (
                  <li key={item.id} className="parityListItem">
                    <div className="parityItemMain">
                      <strong>{item.title}</strong>
                      <span className="parityMuted">{item.url}</span>
                      {item.note && <span className="parityMuted">Note: {item.note}</span>}
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <div className="parityBox">
              <strong>Warning:</strong> Anyone with this link can view these{" "}
              {preview?.items.length ?? selectedIds.length} selected bookmark(s)
              for 14 days or until you revoke it. Your account details and later
              private edits are never shown.
            </div>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            <div className="actions">
              <button type="button" onClick={() => close(false)}>
                Cancel
              </button>
              <button
                type="button"
                className="primary"
                disabled={busy || !preview || preview.items.length === 0}
                onClick={() => void createLink()}
              >
                {busy ? "Creating…" : "Create share link"}
              </button>
            </div>
          </>
        )}
      </div>
    </Dialog>
  );
}

export function ManageSharesDialog({
  onChanged,
  close,
}: {
  onChanged: (msg: string) => void;
  close: () => void;
}) {
  const [links, setLinks] = useState<ManagedShareLink[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyId, setBusyId] = useState<number | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const res = await api<{ items: ManagedShareLink[] }>("/shares");
      setLinks(res.items);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function revoke(id: number) {
    setBusyId(id);
    try {
      await api(`/shares/${id}/revoke`, "POST");
      onChanged("Shared link revoked");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyId(null);
    }
  }

  return (
    <Dialog title="Manage shared links" close={close}>
      <div className="stack">
        <p className="parityMuted">
          Includes share links created in Telegram and on the dashboard. Tokens
          are stored hashed and never shown again after creation.
        </p>
        {loading && <p className="parityMuted">Loading shared links…</p>}
        {!loading && links.length === 0 && (
          <p className="parityMuted">You haven’t created any shared links yet.</p>
        )}
        {!loading && links.length > 0 && (
          <ul className="parityList">
            {links.map((link) => (
              <li key={link.id} className="parityListItem parityCol">
                <div className="parityRowBetween">
                  <div>
                    <strong>
                      {link.item_count} link(s) ·{" "}
                      <span className={"parityStatus " + link.status}>
                        {link.status}
                      </span>
                    </strong>
                    <div className="parityMuted">
                      Expires {new Date(link.expires_at).toLocaleDateString()} ·{" "}
                      {link.include_notes ? "Notes included" : "Notes off"}
                    </div>
                  </div>
                  {link.status === "active" && (
                    <button
                      type="button"
                      className="danger"
                      disabled={busyId === link.id}
                      onClick={() => void revoke(link.id)}
                    >
                      <Trash2 size={13} /> Revoke
                    </button>
                  )}
                </div>
                <ul className="paritySubList">
                  {link.items.map((it, idx) => (
                    <li key={idx}>
                      <a href={it.url} target="_blank" rel="noreferrer">
                        {it.title}
                      </a>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" onClick={close}>
            Close
          </button>
        </div>
      </div>
    </Dialog>
  );
}

export function TopicsDialog({
  categories,
  onChanged,
  close,
}: {
  categories: Category[];
  onChanged: (msg: string) => void;
  close: () => void;
}) {
  const [reviews, setReviews] = useState<PendingTopicReview[]>([]);
  const [chosen, setChosen] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [busyToken, setBusyToken] = useState<string | null>(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const res = await api<{ items: PendingTopicReview[] }>("/topics");
      setReviews(res.items);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void load();
  }, []);

  async function accept(token: string, categoryId?: number) {
    setBusyToken(token);
    setError("");
    try {
      const res = await api<{ folder: string }>(
        `/topics/${encodeURIComponent(token)}/accept`,
        "POST",
        { category_id: categoryId ?? null },
      );
      onChanged(`Filed under ${res.folder}`);
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyToken(null);
    }
  }

  async function skip(token: string) {
    setBusyToken(token);
    setError("");
    try {
      await api(`/topics/${encodeURIComponent(token)}/skip`, "POST");
      onChanged("Topic review skipped");
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusyToken(null);
    }
  }

  const topicFolders = categories.filter((c) => !c.site_key);

  return (
    <Dialog title="Pending video topics" close={close}>
      <div className="stack">
        {loading && <p className="parityMuted">Loading pending topics…</p>}
        {!loading && reviews.length === 0 && (
          <p className="parityMuted">No pending video topic reviews right now.</p>
        )}
        {!loading && reviews.length > 0 && (
          <ul className="parityList">
            {reviews.map((rev) => (
              <li key={rev.token} className="parityListItem parityCol">
                <div className="parityItemMain">
                  <a href={rev.url} target="_blank" rel="noreferrer">
                    <strong>{rev.title}</strong>
                  </a>
                  {rev.category_name && (
                    <span className="parityMuted">
                      Suggested folder: {rev.category_name}
                    </span>
                  )}
                  {rev.summary && <p className="parityMuted">{rev.summary}</p>}
                </div>
                <div className="parityChipRow">
                  {rev.category_name && (
                    <button
                      type="button"
                      className="primary"
                      disabled={busyToken === rev.token}
                      onClick={() => void accept(rev.token)}
                    >
                      Accept {rev.category_name}
                    </button>
                  )}
                  <select
                    aria-label={`Choose folder for ${rev.title}`}
                    value={chosen[rev.token] ?? ""}
                    onChange={(e) =>
                      setChosen((prev) => ({
                        ...prev,
                        [rev.token]: e.target.value,
                      }))
                    }
                  >
                    <option value="">Choose another folder…</option>
                    {topicFolders.map((c) => (
                      <option key={c.id} value={String(c.id)}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  {chosen[rev.token] && (
                    <button
                      type="button"
                      disabled={busyToken === rev.token}
                      onClick={() =>
                        void accept(rev.token, Number(chosen[rev.token]))
                      }
                    >
                      File here
                    </button>
                  )}
                  <button
                    type="button"
                    disabled={busyToken === rev.token}
                    onClick={() => void skip(rev.token)}
                  >
                    Skip
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" onClick={close}>
            Close
          </button>
        </div>
      </div>
    </Dialog>
  );
}

export function HelpDialog({ close }: { close: () => void }) {
  return (
    <Dialog title="Smart Bookmark Help" close={close}>
      <div className="stack">
        <p className="parityMuted">
          Manage your reminders, batch saves, shared links, pending video
          topics, folders, and tags here—synced with your Telegram account.
          Bot chat commands and forwarding stay in Telegram.
        </p>
        <ul className="parityList">
          <li className="parityListItem parityCol">
            <strong>Remind me</strong>
            <span className="parityMuted">
              Click Remind me on any bookmark or open Reminders to schedule with
              In 1 hour, Tomorrow morning, Countdown (Y/M/D/H/Min), or exact
              Calendar Date &amp; Time. Due reminders appear in the bell and
              Telegram.
            </span>
          </li>
          <li className="parityListItem parityCol">
            <strong>Batch save</strong>
            <span className="parityMuted">
              Paste multiple links or free text at once. Duplicates are kept
              untouched, and shared bundle links are recognized instead of saved
              as wrappers.
            </span>
          </li>
          <li className="parityListItem parityCol">
            <strong>Share selected &amp; Shared links</strong>
            <span className="parityMuted">
              Check bookmarks across pages, preview with optional notes, create
              a 14-day share link, or revoke active links anytime.
            </span>
          </li>
          <li className="parityListItem parityCol">
            <strong>Pending topics &amp; Folders</strong>
            <span className="parityMuted">
              Review pending video topics from Telegram, organize nested topic
              folders, and search quickly with Ctrl+K.
            </span>
          </li>
        </ul>
        <div className="actions">
          <button type="button" className="primary" onClick={close}>
            Got it
          </button>
        </div>
      </div>
    </Dialog>
  );
}
