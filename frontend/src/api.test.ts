import { expect, it, vi } from "vitest";
import {
  authenticate,
  bookmarkQuery,
  localhostLoginUrl,
  parseTags,
  readReminderMarkers,
  reminderMarkerKey,
  saveReminderMarkers,
  shareBotDeepLink,
} from "./api";
it("retains uncategorized, favorite and escaped search when paging", () => {
  const query = new URLSearchParams(
    bookmarkQuery(" a&b ", "0", true, "newest", 2),
  );
  expect(Object.fromEntries(query)).toEqual({
    q: "a&b",
    category_id: "0",
    favorite: "true",
    sort: "newest",
    page: "2",
    page_size: "12",
  });
});
it("omits inactive filters", () =>
  expect(bookmarkQuery(" ", "", false, "title", 1)).toBe(
    "sort=title&page=1&page_size=12",
  ));
it("combines topics, platforms and exact tags across pages", () => {
  const params = new URLSearchParams(bookmarkQuery("", "12", false, "newest", 2, false, "youtube.com", "4"));
  expect(params.get("category_id")).toBe("12");
  expect(params.get("source")).toBe("youtube.com");
  expect(params.get("tag_id")).toBe("4");
  expect(params.get("page")).toBe("2");
  expect(params.has("source_root")).toBe(false);
});
it("trims tags and drops blank or repeated values", () =>
  expect(parseTags(" web, , web, reading ")).toEqual(["web", "reading"]));

it("returns a Telegram localhost sign-in to the same dashboard origin", () => {
  expect(localhostLoginUrl("http://127.0.0.1:8000/#token=abc&return_to_localhost=1"))
    .toBe("http://localhost:8000/#token=abc");
  expect(localhostLoginUrl("http://127.0.0.1:8000/#token=abc")).toBeUndefined();
  expect(localhostLoginUrl("http://127.0.0.1:8000/login#return_to_localhost=1"))
    .toBe("http://localhost:8000/login");
  expect(localhostLoginUrl("https://other.example/#token=abc&return_to_localhost=1")).toBeUndefined();
});

it("submits username and password in the sign-in request body", async () => {
  const credentials = { username: "reader", password: "sample password" };
  const fetch = vi.fn().mockResolvedValue(
    Response.json({ id: 1, csrf_token: "example" }),
  );
  vi.stubGlobal("fetch", fetch);
  try {
    await expect(authenticate("/auth/login", credentials)).resolves.toMatchObject({ id: 1 });
    expect(fetch).toHaveBeenCalledWith(
      "/api/v1/auth/login",
      expect.objectContaining({ method: "POST", body: JSON.stringify(credentials) }),
    );
  } finally {
    vi.unstubAllGlobals();
  }
});

it("isolates reminder read markers per account and tracks id + remind_at", () => {
  const store = new Map<string, string>();
  const storage = {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => {
      store.set(k, v);
    },
  };
  const first = { id: 10, remind_at: "2026-12-23T10:00:00+00:00" };
  const rescheduled = { id: 10, remind_at: "2026-12-24T09:00:00+00:00" };
  saveReminderMarkers(1, [reminderMarkerKey(first)], storage);

  expect(readReminderMarkers(1, storage).has(reminderMarkerKey(first))).toBe(true);
  expect(readReminderMarkers(1, storage).has(reminderMarkerKey(rescheduled))).toBe(false);
  expect(readReminderMarkers(2, storage).has(reminderMarkerKey(first))).toBe(false);
});

it("builds Telegram deep links for valid share tokens and bot usernames", () => {
  expect(shareBotDeepLink("@MyBookmarkBot", "AbCdEfGhIjKlMnOpQrStUv")).toBe(
    "https://t.me/MyBookmarkBot?start=share_AbCdEfGhIjKlMnOpQrStUv",
  );
  expect(shareBotDeepLink("", "AbCdEfGhIjKlMnOpQrStUv")).toBeUndefined();
  expect(shareBotDeepLink("MyBookmarkBot", "short")).toBeUndefined();
});
