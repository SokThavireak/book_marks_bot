export interface Category {
  id: number;
  name: string;
  color: string;
  icon: string;
  user_id: number | null;
  site_key: string | null;
  description?: string | null;
  keywords?: string | null;
  auto_keywords?: string | null;
  reason?: string;
}
export interface NewFolderSuggestion {
  topic_key: string;
  name: string;
  count: number;
  bookmark_ids: number[];
  sample_titles: string[];
}
export interface SourceGroup {
  key: string;
  name: string;
  category_ids: number[];
  has_direct_links: boolean;
}
export interface Bookmark {
  id: number;
  url: string;
  title: string;
  description: string | null;
  domain: string;
  source: Pick<SourceGroup, "key" | "name">;
  category_id: number | null;
  is_favorite: boolean;
  tags: { id: number; name: string }[];
  created_at: string;
}
export interface Profile {
  id: number;
  first_name: string | null;
  username: string | null;
  email?: string | null;
  timezone?: string | null;
  csrf_token: string;
}
export interface AuthConfig {
  email_auth_enabled: boolean;
  google_auth_enabled: boolean;
  google_client_id: string | null;
  bot_username: string;
}
export interface EmailVerificationState {
  attempt_token: string;
  masked_email: string;
  delivery_failed: boolean;
  detail: string | null;
  cooldown_seconds: number;
  expires_in_minutes: number;
}
export interface AccountMethods {
  email: string | null;
  email_verified: boolean;
  has_email_password: boolean;
  has_password: boolean;
  username: string | null;
  google_connected: boolean;
  google_email: string | null;
  telegram_connected: boolean;
  telegram_username: string | null;
}
export interface TelegramLinkInfo {
  token: string;
  expires_in_minutes: number;
  bot_link: string;
  bot_command: string;
}
export interface UpcomingReminder {
  id: number;
  bookmark_id: number;
  title: string;
  url: string;
  remind_at: string;
  local_time: string;
  status: string;
}
export interface ReminderPreview {
  remind_at: string;
  epoch: number;
  local_time: string;
  timezone: string;
  is_ambiguous: boolean;
  offset_label: string | null;
}
export interface BatchSaveResult {
  saved: Bookmark[];
  existing: Bookmark[];
  failed: { url: string; reason: string }[];
  share_links: { url: string; token: string }[];
  counts: { saved: number; existing: number; failed: number; share_links: number };
}
export interface SharePreviewResult {
  items: { id: number; title: string; url: string; note?: string }[];
  removed_count: number;
  include_notes: boolean;
  preview_hash: string;
}
export interface ManagedShareLink {
  id: number;
  item_count: number;
  items: SharedItem[];
  include_notes: boolean;
  created_at: string;
  expires_at: string;
  revoked_at: string | null;
  status: "active" | "expired" | "revoked";
}
export interface PendingTopicReview {
  bookmark_id: number;
  token: string;
  state: string;
  category_name: string | null;
  summary: string | null;
  basis: string | null;
  title: string;
  url: string;
}
export interface Stats {
  total: number;
  categories: number;
  favorites: number;
  uncategorized: number;
}
export interface ReminderNotification {
  id: number;
  bookmark_id: number;
  title: string;
  url: string;
  remind_at: string;
  status: string;
}
export interface SharedItem {
  title: string;
  url: string;
  note?: string;
}
export interface SharedBundle {
  items: SharedItem[];
  expires_at: string;
  bot_username: string | null;
}

let csrf = "";
let accountId: number | undefined;
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly body?: Record<string, unknown>,
  ) {
    super(message);
  }
}
export async function apiResponse(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
): Promise<Response> {
  const headers: Record<string, string> = {};
  if (typeof window !== "undefined" && window.self !== window.top && window.location.pathname === "/telegram") {
    headers["X-Bookmark-Embedded"] = "1";
  }
  if (accountId !== undefined) headers["X-Bookmark-User"] = String(accountId);
  if (data !== undefined) headers["Content-Type"] = "application/json";
  if (method !== "GET" && csrf) headers["X-CSRF-Token"] = csrf;
  const response = await fetch("/api/v1" + path, {
    method,
    credentials: "same-origin",
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
    signal,
  });
  if (!response.ok) {
    const details = await response.json().catch(() => ({}));
    if (response.status === 401 && csrf) {
      csrf = "";
      accountId = undefined;
      window.dispatchEvent(new Event("session-expired"));
    }
    throw new ApiError(
      typeof details.detail === "string"
        ? details.detail
        : "Request failed. Please try again.",
      response.status,
      details && typeof details === "object" ? details : undefined,
    );
  }
  return response;
}

export async function api<T>(
  path: string,
  method = "GET",
  data?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await apiResponse(path, method, data, signal);
  return response.status === 204 ? (undefined as T) : response.json();
}
export function localhostLoginUrl(href: string): string | undefined {
  const url = new URL(href);
  if (url.hostname !== "127.0.0.1") return;
  const params = new URLSearchParams(url.hash.slice(1));
  if (params.get("return_to_localhost") !== "1") return;
  params.delete("return_to_localhost");
  url.hostname = "localhost";
  url.hash = params.toString();
  return url.href;
}

export async function authenticate(path = "/auth/me", data?: object) {
  const user = await api<Profile>(path, data ? "POST" : "GET", data);
  accountId = user.id;
  csrf = user.csrf_token;
  return user;
}
export function parseTags(text: string) {
  return [
    ...new Set(
      text
        .split(",")
        .map((tag) => tag.trim())
        .filter(Boolean),
    ),
  ];
}
export function bookmarkQuery(
  query: string,
  category: string,
  favorite: boolean,
  sort: string,
  page: number,
  recent = false,
  source = "",
  tagId = "",
) {
  const params = new URLSearchParams({
    sort,
    page: String(page),
    page_size: "12",
  });
  if (query.trim()) params.set("q", query.trim());
  if (category) params.set("category_id", category);
  if (favorite) params.set("favorite", "true");
  if (recent) params.set("recent", "true");
  if (source) params.set("source", source);
  if (tagId) params.set("tag_id", tagId);
  return params.toString();
}
export function reminderMarkerKey(
  item: Pick<ReminderNotification, "id" | "remind_at">,
) {
  return `${item.id}:${item.remind_at}`;
}
export function reminderStorageKey(userId: number) {
  return `reminders_read_u${userId}`;
}
export function readReminderMarkers(
  userId: number,
  storage: Pick<Storage, "getItem"> = localStorage,
): Set<string> {
  try {
    const raw = storage.getItem(reminderStorageKey(userId));
    if (!raw) return new Set();
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed)
      ? new Set(parsed.filter((v): v is string => typeof v === "string"))
      : new Set();
  } catch {
    return new Set();
  }
}
export function saveReminderMarkers(
  userId: number,
  markers: Iterable<string>,
  storage: Pick<Storage, "setItem"> = localStorage,
) {
  try {
    storage.setItem(
      reminderStorageKey(userId),
      JSON.stringify([...new Set(markers)].slice(-200)),
    );
  } catch {
    // Ignore storage quota or private-mode errors.
  }
}
export function shareBotDeepLink(
  botUsername: string | null | undefined,
  token: string,
): string | undefined {
  const cleanUser = (botUsername ?? "").replace(/^@/, "").trim();
  const cleanToken = token.trim();
  if (!cleanUser || !/^[A-Za-z0-9_-]{16,80}$/.test(cleanToken)) return;
  return `https://t.me/${encodeURIComponent(cleanUser)}?start=share_${encodeURIComponent(cleanToken)}`;
}
