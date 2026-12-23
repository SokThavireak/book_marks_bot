import {
  Fragment,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  Bookmark as BookmarkIcon,
  Library,
  Clock,
  Star,
  Inbox,
  Search,
  Plus,
  Grid2X2,
  List,
  Menu,
  Settings,
  Sun,
  Moon,
  Folder,
  ChevronRight,
  ChevronLeft,
  ArrowDownUp,
  SlidersHorizontal,
  Globe,
  Tag,
  PanelLeftClose,
  LogOut,
  Check,
  FolderPlus,
  Bell,
  X,
  ExternalLink,
  Layers,
  Link2,
  Share2,
  HelpCircle,
} from "lucide-react";
import {
  api,
  bookmarkQuery,
  readReminderMarkers,
  reminderMarkerKey,
  saveReminderMarkers,
  type Profile,
  type Bookmark,
  type Category,
  type NewFolderSuggestion,
  type PendingTopicReview,
  type ReminderNotification,
  type SourceGroup,
  type Stats,
  type UpcomingReminder,
} from "./api";
import {
  BatchSaveDialog,
  HelpDialog,
  ManageSharesDialog,
  ReminderDialog,
  ShareSelectedDialog,
  TopicsDialog,
} from "./ParityDialogs";
import { SignInMethods } from "./SignInMethods";
import { Dialog, Logo, useDebounce } from "./common";
import { Card } from "./Card";
import { FolderNavigation, Subfolders } from "./CategoryNavigation";
import {
  categoryFolders,
  categoryPath,
  folderKey,
} from "./categoryFolders";
import { Editor } from "./Editor";
import { getSavedLang, LANGUAGES, saveLang, tr, type Lang } from "./i18n";

const views = [
  { name: "All bookmarks", icon: Library },
  { name: "Recently added", icon: Clock },
  { name: "Favorites", icon: Star },
  { name: "Uncategorized", icon: Inbox },
];
const metrics = [
  { label: "Total bookmarks", key: "total", icon: BookmarkIcon, color: "blue" },
  { label: "Categories", key: "categories", icon: Folder, color: "violet" },
  { label: "Favorites", key: "favorites", icon: Star, color: "orange" },
  { label: "Uncategorized", key: "uncategorized", icon: Inbox, color: "mint" },
] as const;
export function Dashboard({
  user,
  logout,
}: {
  user: Profile;
  logout: () => void;
}) {
  const [categories, setCategories] = useState<Category[]>([]),
    [sources, setSources] = useState<SourceGroup[]>([]),
    [tags, setTags] = useState<Bookmark["tags"]>([]),
    [stats, setStats] = useState<Stats | null>(null),
    [items, setItems] = useState<Bookmark[]>([]),
    [total, setTotal] = useState(0);
  const [previewId, setPreviewId] = useState<number | null>(null);
  const stopPreview = useCallback((id: number) => {
    setPreviewId((current) => (current === id ? null : current));
  }, []);
  const [view, setView] = useState("All bookmarks"),
    [category, setCategory] = useState(""),
    [platform, setPlatform] = useState(""),
    [tagId, setTagId] = useState(""),
    [search, setSearch] = useState(""),
    [sort, setSort] = useState("newest"),
    [page, setPage] = useState(1),
    [refresh, setRefresh] = useState(0);
  const [loading, setLoading] = useState(true),
    [error, setError] = useState(""),
    [toast, setToast] = useState(""),
    [sidebar, setSidebar] = useState(false);
  const [layout, setLayout] = useState(
      localStorage.getItem("layout") ?? "grid",
    ),
    [dark, setDark] = useState(localStorage.getItem("theme") === "dark"),
    [lang, setLang] = useState<Lang>(getSavedLang);
  const [editor, setEditor] = useState<Bookmark | null | undefined>(),
    [deleting, setDeleting] = useState<Bookmark | null>(null),
    [settings, setSettings] = useState(false),
    [addingCategory, setAddingCategory] = useState(false),
    [movingFolder, setMovingFolder] = useState<Category | null>(null),
    [parentPath, setParentPath] = useState(""),
    [categoryName, setCategoryName] = useState(""),
    [categoryDesc, setCategoryDesc] = useState(""),
    [categoryKeywords, setCategoryKeywords] = useState(""),
    [categoryError, setCategoryError] = useState(""),
    [folderSuggestions, setFolderSuggestions] = useState<NewFolderSuggestion[]>([]),
    [addingTag, setAddingTag] = useState(false),
    [tagName, setTagName] = useState(""),
    [tagError, setTagError] = useState("");
  const [dueReminders, setDueReminders] = useState<ReminderNotification[]>([]),
    [upcomingReminders, setUpcomingReminders] = useState<UpcomingReminder[]>([]),
    [userTimezone, setUserTimezone] = useState<string | null>(
      user.timezone ?? null,
    ),
    [pendingTopicsCount, setPendingTopicsCount] = useState(0),
    [readMarkers, setReadMarkers] = useState<Set<string>>(() =>
      readReminderMarkers(user.id),
    ),
    [bellOpen, setBellOpen] = useState(false),
    [selectedIds, setSelectedIds] = useState<number[]>([]),
    [reminderModal, setReminderModal] = useState<
      Bookmark | null | undefined
    >(undefined),
    [batchOpen, setBatchOpen] = useState(false),
    [shareOpen, setShareOpen] = useState(false),
    [manageSharesOpen, setManageSharesOpen] = useState(false),
    [topicsOpen, setTopicsOpen] = useState(false),
    [helpOpen, setHelpOpen] = useState(false);
  const delayed = useDebounce(search),
    searchRef = useRef<HTMLInputElement>(null),
    bellRef = useRef<HTMLDivElement>(null);
  const unreadReminders = useMemo(
    () => dueReminders.filter((item) => !readMarkers.has(reminderMarkerKey(item))),
    [dueReminders, readMarkers],
  );
  useEffect(() => {
    setReadMarkers(readReminderMarkers(user.id));
  }, [user.id]);
  useEffect(() => {
    if (!bellOpen) return;
    const onPointer = (event: MouseEvent) => {
      if (bellRef.current && !bellRef.current.contains(event.target as Node)) {
        setBellOpen(false);
      }
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setBellOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      window.removeEventListener("keydown", onKey);
    };
  }, [bellOpen]);
  function dismissReminder(item: ReminderNotification) {
    setReadMarkers((current) => {
      const next = new Set(current);
      next.add(reminderMarkerKey(item));
      saveReminderMarkers(user.id, next);
      return next;
    });
  }
  function markAllRemindersRead() {
    setReadMarkers((current) => {
      const next = new Set(current);
      for (const item of dueReminders) next.add(reminderMarkerKey(item));
      saveReminderMarkers(user.id, next);
      return next;
    });
  }
  const label = user.first_name || user.username || "Telegram user";
  const folders = useMemo(
    () => categoryFolders(categories),
    [categories],
  );
  const currentFolder = folders.index.get(category);
  const virtualFolder = !!currentFolder && !currentFolder.category;
  const topic = currentFolder?.category;
  const heading = currentFolder?.name ?? tr(lang, view);
  const query = virtualFolder
    ? null
    : bookmarkQuery(
        delayed,
        view === "Uncategorized" || category === "0"
          ? "0"
          : String(topic?.id ?? ""),
        view === "Favorites",
        sort,
        page,
        view === "Recently added",
        platform,
        tagId,
      );
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    localStorage.setItem("layout", layout);
  }, [layout]);
  useEffect(() => {
    const shortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(""), 3200);
    return () => clearTimeout(id);
  }, [toast]);
  useEffect(() => {
    const lifetime = new AbortController();
    let bookmarksPending = false;
    let summaryPending = false;
    let lastTotal: number | undefined;

    function requestSignal() {
      return AbortSignal.any([lifetime.signal, AbortSignal.timeout(8000)]);
    }

    async function loadSummary(reportError = false) {
      if (summaryPending) return;
      summaryPending = true;
      const signal = requestSignal();
      try {
        const [
          cats,
          sourceGroups,
          availableTags,
          summary,
          remindersResult,
          upcomingResult,
          topicsResult,
        ] = await Promise.all([
          api<Category[]>("/categories", "GET", undefined, signal),
          api<SourceGroup[]>("/sources", "GET", undefined, signal),
          api<Bookmark["tags"]>("/tags", "GET", undefined, signal),
          api<Stats>("/stats", "GET", undefined, signal),
          api<{ items: ReminderNotification[] }>(
            "/notifications/reminders",
            "GET",
            undefined,
            signal,
          ).catch(() => ({ items: [] })),
          api<{ timezone: string | null; items: UpcomingReminder[] }>(
            "/reminders",
            "GET",
            undefined,
            signal,
          ).catch(() => ({ timezone: userTimezone, items: [] })),
          api<{ items: PendingTopicReview[] }>(
            "/topics",
            "GET",
            undefined,
            signal,
          ).catch(() => ({ items: [] })),
        ]);
        if (lifetime.signal.aborted) return;
        setCategories(cats);
        setSources(sourceGroups);
        setTags(availableTags);
        setStats(summary);
        setDueReminders(remindersResult.items);
        setUpcomingReminders(upcomingResult.items);
        if (upcomingResult.timezone !== undefined) {
          setUserTimezone(upcomingResult.timezone);
        }
        setPendingTopicsCount(topicsResult.items.length);
      } catch (error) {
        if (!lifetime.signal.aborted && reportError) setToast((error as Error).message);
      } finally {
        summaryPending = false;
      }
    }

    async function loadBookmarks(visibleLoading = false) {
      if (bookmarksPending || (query === null && !visibleLoading)) return;
      bookmarksPending = true;
      if (visibleLoading) {
        setLoading(true);
        setError("");
      }
      try {
        const result = query === null
          ? { items: [], total: 0 }
          : await api<{ items: Bookmark[]; total: number }>("/bookmarks?" + query, "GET", undefined, requestSignal());
        if (lifetime.signal.aborted) return;
        setItems(result.items);
        setTotal(result.total);
        setError("");
        if (page > 1 && !result.items.length) setPage(Math.max(1, Math.ceil(result.total / 12)));
        if (lastTotal !== undefined && lastTotal !== result.total) void loadSummary();
        lastTotal = result.total;
      } catch (error) {
        if (!lifetime.signal.aborted && visibleLoading) setError((error as Error).message);
      } finally {
        if (!lifetime.signal.aborted && visibleLoading) setLoading(false);
        bookmarksPending = false;
      }
    }

    function syncVisibleDashboard() {
      if (document.visibilityState !== "visible") return;
      void loadBookmarks();
      void loadSummary();
    }

    void loadSummary(true);
    void loadBookmarks(true);
    const bookmarksTimer = window.setInterval(() => {
      if (document.visibilityState === "visible") void loadBookmarks();
    }, 2000);
    const summaryTimer = window.setInterval(() => {
      if (document.visibilityState === "visible") void loadSummary();
    }, 15000);
    document.addEventListener("visibilitychange", syncVisibleDashboard);
    window.addEventListener("focus", syncVisibleDashboard);
    window.addEventListener("pageshow", syncVisibleDashboard);
    return () => {
      lifetime.abort();
      window.clearInterval(bookmarksTimer);
      window.clearInterval(summaryTimer);
      document.removeEventListener("visibilitychange", syncVisibleDashboard);
      window.removeEventListener("focus", syncVisibleDashboard);
      window.removeEventListener("pageshow", syncVisibleDashboard);
    };
  }, [query, refresh, page]);
  function reload(message: string) {
    setRefresh((n) => n + 1);
    setToast(message);
  }
  function navigate(name: string, cat = "") {
    setPreviewId(null);
    setView(name);
    setCategory(cat);
    setPage(1);
    setSidebar(false);
    if (name === "Recently added") setSort("newest");
  }
  function openFolder(key: string) {
    navigate("All bookmarks", key);
  }
  function filterSource(key: string) {
    setPlatform(key);
    setPreviewId(null);
    setPage(1);
  }
  function filterTag(id: string) {
    setTagId(id);
    setPreviewId(null);
    setPage(1);
  }
  function newCategory(move: Category | null = null) {
    setCategoryError("");
    setMovingFolder(move);
    setCategoryName(move ? categoryPath(move.name).at(-1)! : "");
    setParentPath(move
      ? categoryPath(move.name).slice(0, -1).join(" / ")
      : currentFolder?.path.join(" / ") ?? "");
    setCategoryDesc("");
    setCategoryKeywords("");
    setAddingCategory(true);
  }
  async function mutate(action: () => Promise<unknown>, message: string) {
    try {
      await action();
      reload(message);
    } catch (e) {
      setToast((e as Error).message);
    }
  }
  return (
    <div className="shell">
      {sidebar && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => setSidebar(false)}
        />
      )}
      <aside className={sidebar ? "open" : ""}>
        <div className="brand">
          <Logo />
          <button
            className="icon mobile"
            aria-label="Close sidebar"
            onClick={() => setSidebar(false)}
          >
            <PanelLeftClose />
          </button>
        </div>
        <div className="sideScroll">
          <h2>{tr(lang, "library")}</h2>
          <nav>
            {views.map(({ name, icon: Icon }) => (
              <button
                key={name}
                className={view === name && !category ? "active" : ""}
                onClick={() => navigate(name)}
              >
                <Icon size={17} />
                {tr(lang, name)}
                {name === "All bookmarks" && stats && (
                  <small>{stats.total}</small>
                )}
              </button>
            ))}
          </nav>
          <div className="sideLabel">
            <h2>{tr(lang, "topics")}</h2>
            <button
              className="icon"
              aria-label="Create category"
              onClick={() => newCategory()}
            >
              <Plus size={16} />
            </button>
          </div>
          <FolderNavigation
            folders={folders.roots}
            selected={category}
            open={openFolder}
          />
          <div className="sideLabel">
            <h2>{tr(lang, "tags")}</h2>
            <button
              className="icon"
              aria-label={tr(lang, "createTag")}
              onClick={() => {
                setTagName("");
                setTagError("");
                setAddingTag(true);
              }}
            >
              <Plus size={16} />
            </button>
          </div>
          <div className="sideTags">
            {tags.length ? (
              tags.map((tag) => {
                const active = tagId === String(tag.id);
                return (
                  <button
                    key={tag.id}
                    type="button"
                    className={active ? "tag active" : "tag"}
                    aria-pressed={active}
                    onClick={() => filterTag(active ? "" : String(tag.id))}
                  >
                    #{tag.name}
                  </button>
                );
              })
            ) : (
              <span className="sideEmpty">{tr(lang, "noTagsYet")}</span>
            )}
          </div>
        </div>
        <button
          className="settings"
          onClick={() => {
            setSettings(true);
            setSidebar(false);
          }}
        >
          <Settings size={18} />
          {tr(lang, "settings")}
        </button>
      </aside>
      <main className="workspace">
        <header className="toolbar">
          <button
            className="mobile icon"
            aria-label="Open navigation"
            onClick={() => setSidebar(true)}
          >
            <Menu />
          </button>
          <label className="search">
            <Search size={18} />
            <input
              ref={searchRef}
              type="search"
              aria-label="Search bookmarks"
              placeholder={tr(lang, "searchPlaceholder")}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
            />
            <kbd>Ctrl K</kbd>
          </label>
          <div className="tools">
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
            <button
              className="primary"
              aria-label="Add bookmark"
              onClick={() => setEditor(null)}
            >
              <Plus size={17} />
              <span>{tr(lang, "addBookmark")}</span>
            </button>
            <div className="bellWrap" ref={bellRef}>
              <button
                type="button"
                className="icon bellBtn"
                aria-label={
                  unreadReminders.length
                    ? `${unreadReminders.length} due reminders`
                    : "Due reminders"
                }
                aria-expanded={bellOpen}
                aria-controls="reminder-notifications"
                onClick={() => setBellOpen((open) => !open)}
              >
                <Bell size={17} aria-hidden="true" />
                {unreadReminders.length > 0 && (
                  <span className="bellBadge" aria-hidden="true">
                    {unreadReminders.length > 99 ? "99+" : unreadReminders.length}
                  </span>
                )}
              </button>
              {bellOpen && (
                <section
                  id="reminder-notifications"
                  className="notifPanel"
                  role="region"
                  aria-label="Due reminders"
                >
                  <div className="notifHead">
                    <strong>Due reminders</strong>
                    <div className="notifHeadActions">
                      {unreadReminders.length > 0 && (
                        <button
                          type="button"
                          className="notifClear"
                          onClick={markAllRemindersRead}
                        >
                          Mark all read
                        </button>
                      )}
                      <button
                        type="button"
                        className="icon"
                        aria-label="Close reminders"
                        onClick={() => setBellOpen(false)}
                      >
                        <X size={15} />
                      </button>
                    </div>
                  </div>
                  {unreadReminders.length === 0 ? (
                    <p className="notifEmpty">No due reminders.</p>
                  ) : (
                    <ul className="notifList">
                      {unreadReminders.map((item) => (
                        <li key={reminderMarkerKey(item)} className="notifItem">
                          <div className="notifBody">
                            <a
                              href={item.url}
                              target="_blank"
                              rel="noreferrer"
                              className="notifLink"
                            >
                              <span>{item.title}</span>
                              <ExternalLink size={12} aria-hidden="true" />
                            </a>
                            <span className="notifTime">
                              {new Date(item.remind_at).toLocaleString()}
                            </span>
                          </div>
                          <button
                            type="button"
                            className="notifDismiss"
                            aria-label={`Dismiss reminder for ${item.title}`}
                            onClick={() => dismissReminder(item)}
                          >
                            Dismiss
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </section>
              )}
            </div>
            <button
              className="icon theme"
              aria-label={dark ? "Use light mode" : "Use dark mode"}
              onClick={() => setDark(!dark)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button
              className="avatar"
              onClick={() => setSettings(true)}
              aria-label={"Profile for " + label}
            >
              {label[0].toUpperCase()}
            </button>
          </div>
        </header>
        <div className="content">
          <div className="crumb" role="navigation" aria-label="Folder path">
            <Library size={14} aria-hidden="true" />
            {currentFolder ? (
              <>
                <button type="button" onClick={() => navigate("All bookmarks")}>
                  Library
                </button>
                {currentFolder.path.map((part, index) => {
                  const key = folderKey(currentFolder.path.slice(0, index + 1));
                  return (
                    <Fragment key={key}>
                      <ChevronRight size={13} aria-hidden="true" />
                      {key === currentFolder.key ? (
                        <span aria-current="page">{part}</span>
                      ) : (
                        <button type="button" onClick={() => openFolder(key)}>
                          {part}
                        </button>
                      )}
                    </Fragment>
                  );
                })}
              </>
            ) : (
              <>
                Library <ChevronRight size={13} aria-hidden="true" />
                <span aria-current="page">{heading}</span>
              </>
            )}
          </div>
          <div className="folderHeading">
            <h1>{heading}</h1>
            {currentFolder && (
              <div className="folderControls">
                <button type="button" onClick={() => newCategory()}>
                  <FolderPlus size={16} /> {tr(lang, "newSubfolder")}
                </button>
                {topic && topic.user_id !== null && (
                  <button type="button" onClick={() => newCategory(topic)}>
                    {tr(lang, "moveFolder")}
                  </button>
                )}
              </div>
            )}
          </div>
          <div className="metrics">
            {metrics.map(({ label, key, icon: Icon, color }) => (
              <div className={"metric " + color} key={key}>
                <span className="metricIcon">
                  <Icon size={18} />
                </span>
                <div>
                  <span>{tr(lang, label)}</span>
                  <strong>{stats?.[key] ?? "—"}</strong>
                </div>
              </div>
            ))}
          </div>
          <div className="parityBar" role="toolbar" aria-label="Bookmark tools">
            <button
              type="button"
              className="parityToolBtn"
              onClick={() => setBatchOpen(true)}
            >
              <Layers size={15} aria-hidden="true" />
              <span>Batch save</span>
            </button>
            <button
              type="button"
              className="parityToolBtn"
              onClick={() => setReminderModal(null)}
            >
              <Clock size={15} aria-hidden="true" />
              <span>
                Reminders
                {upcomingReminders.length > 0
                  ? ` (${upcomingReminders.length})`
                  : ""}
              </span>
            </button>
            <button
              type="button"
              className="parityToolBtn"
              onClick={() => setManageSharesOpen(true)}
            >
              <Link2 size={15} aria-hidden="true" />
              <span>Shared links</span>
            </button>
            <button
              type="button"
              className="parityToolBtn"
              onClick={() => setTopicsOpen(true)}
            >
              <Inbox size={15} aria-hidden="true" />
              <span>
                Pending topics
                {pendingTopicsCount > 0 ? ` (${pendingTopicsCount})` : ""}
              </span>
            </button>
            <button
              type="button"
              className="parityToolBtn"
              onClick={() => setHelpOpen(true)}
            >
              <HelpCircle size={15} aria-hidden="true" />
              <span>Help</span>
            </button>
          </div>
          {selectedIds.length > 0 && (
            <div className="selectionBar" role="region" aria-label="Selected bookmarks">
              <span>
                <strong>{selectedIds.length}</strong> selected
              </span>
              <div className="selectionActions">
                <button
                  type="button"
                  className="primary"
                  onClick={() => setShareOpen(true)}
                >
                  <Share2 size={14} aria-hidden="true" />
                  <span>Share selected</span>
                </button>
                <button
                  type="button"
                  onClick={() => setSelectedIds([])}
                >
                  Clear selection
                </button>
              </div>
            </div>
          )}
          {currentFolder && (
            <Subfolders folders={currentFolder.children} open={openFolder} />
          )}
          {!virtualFolder && (
            <>
              <div className="sectionhead">
                <h2>
                  {delayed ? tr(lang, "searchResults") : tr(lang, "savedLinks")}{" "}
                  <small>{loading ? "…" : total}</small>
                </h2>
                <div className="filters">
                  <label>
                    <SlidersHorizontal />
                    <select
                      aria-label="Filter by category"
                      value={view === "Uncategorized" ? "0" : category}
                      onChange={(e) => {
                        const id = e.target.value;
                        navigate(
                          view === "Uncategorized" ? "All bookmarks" : view,
                          id,
                        );
                      }}
                    >
                      <option value="">{tr(lang, "allCategories")}</option>
                      <option value="0">{tr(lang, "Uncategorized")}</option>
                      {categories.filter((topic) => !topic.site_key).map((topic) => (
                        <option key={topic.id} value={folderKey(categoryPath(topic.name))}>
                          {topic.name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    <Globe />
                    <select aria-label="Filter by platform" value={platform} onChange={(e) => filterSource(e.target.value)}>
                      <option value="">{tr(lang, "allPlatforms")}</option>
                      {sources.map((source) => <option key={source.key} value={source.key}>{source.name}</option>)}
                    </select>
                  </label>
                  <label>
                    <Tag />
                    <select aria-label="Filter by tag" value={tagId} onChange={(e) => filterTag(e.target.value)}>
                      <option value="">{tr(lang, "allTags")}</option>
                      {tags.map((tag) => <option key={tag.id} value={String(tag.id)}>{tag.name}</option>)}
                    </select>
                  </label>
                  <label>
                    <ArrowDownUp />
                    <select
                      aria-label="Sort bookmarks"
                      value={sort}
                      onChange={(e) => {
                        setSort(e.target.value);
                        setPage(1);
                      }}
                    >
                      <option value="newest">Newest first</option>
                      <option value="oldest">Oldest first</option>
                      <option value="title">Title A–Z</option>
                    </select>
                  </label>
                  <div className="segmented">
                    {[
                      { key: "grid", icon: Grid2X2 },
                      { key: "list", icon: List },
                    ].map(({ key, icon: Icon }) => (
                      <button
                        key={key}
                        aria-label={key + " view"}
                        aria-pressed={layout === key}
                        className={layout === key ? "selected" : ""}
                        onClick={() => setLayout(key)}
                      >
                        <Icon size={17} />
                      </button>
                    ))}
                  </div>
                </div>
              </div>
              {error ? (
                <section className="empty" role="alert">
                  <p>{error}</p>
                  <button onClick={() => setRefresh((n) => n + 1)}>
                    Try again
                  </button>
                </section>
              ) : loading ? (
                <div className="cards" aria-label="Loading bookmarks">
                  {[1, 2, 3].map((i) => (
                    <div className="skeleton" key={i} />
                  ))}
                </div>
              ) : items.length ? (
                <div className={"cards " + layout}>
                  {items.map((item) => (
                    <Card
                      key={item.id}
                      item={item}
                      category={categories.find(
                        (c) => c.id === item.category_id && !c.site_key,
                      )}
                      selected={selectedIds.includes(item.id)}
                      onToggleSelect={() =>
                        setSelectedIds((prev) =>
                          prev.includes(item.id)
                            ? prev.filter((id) => id !== item.id)
                            : [...prev, item.id],
                        )
                      }
                      reminderTime={
                        upcomingReminders.find((r) => r.bookmark_id === item.id)
                          ?.local_time
                      }
                      onRemind={() => setReminderModal(item)}
                      onOpenFolder={openFolder}
                      onFilterSource={filterSource}
                      onFilterTag={filterTag}
                      previewActive={previewId === item.id}
                      startPreview={setPreviewId}
                      stopPreview={stopPreview}
                      onEdit={() => setEditor(item)}
                      onDelete={() => setDeleting(item)}
                      notify={setToast}
                      onFavorite={() =>
                        mutate(
                          () =>
                            api("/bookmarks/" + item.id, "PATCH", {
                              is_favorite: !item.is_favorite,
                            }),
                          item.is_favorite
                            ? "Removed from favorites"
                            : "Added to favorites",
                        )
                      }
                    />
                  ))}
                </div>
              ) : (
                <section className="empty">
                  <BookmarkIcon />
                  <h2>
                    {stats?.total
                      ? "No matching bookmarks"
                      : "Your bookmarks will appear here"}
                  </h2>
                  <p>
                    {stats?.total
                      ? "Try another search or filter."
                      : "Send a link to the Telegram bot or add a bookmark here."}
                  </p>
                </section>
              )}
              {total > 12 && (
                <div className="pagination">
                  <button
                    aria-label="Previous page"
                    disabled={page === 1}
                    onClick={() => setPage(page - 1)}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  Page {page} of {Math.ceil(total / 12)}
                  <button
                    aria-label="Next page"
                    disabled={page * 12 >= total}
                    onClick={() => setPage(page + 1)}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </main>
      {editor !== undefined && (
        <Editor
          item={editor}
          categories={categories}
          close={() => setEditor(undefined)}
          saved={() => {
            setEditor(undefined);
            reload(editor ? "Changes saved" : "Bookmark saved");
          }}
        />
      )}
      {deleting && (
        <Dialog title="Delete bookmark?" close={() => setDeleting(null)}>
          <p>Remove “{deleting.title}” from your library?</p>
          <div className="actions">
            <button onClick={() => setDeleting(null)}>Cancel</button>
            <button
              className="destructive"
              onClick={() =>
                mutate(async () => {
                  await api("/bookmarks/" + deleting.id, "DELETE");
                  setDeleting(null);
                }, "Bookmark deleted")
              }
            >
              Delete bookmark
            </button>
          </div>
        </Dialog>
      )}
      {addingTag && (
        <Dialog title={tr(lang, "createTag")} close={() => setAddingTag(false)}>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await api("/tags", "POST", { name: tagName.trim() });
                setAddingTag(false);
                reload("Tag created");
              } catch (e) {
                setTagError((e as Error).message);
              }
            }}
          >
            <label>
              {tr(lang, "tagName")}
              <input
                value={tagName}
                onChange={(e) => setTagName(e.target.value)}
                maxLength={80}
                placeholder="e.g. Python"
                required
              />
            </label>
            {tagError && <p className="error">{tagError}</p>}
            <div className="actions">
              <button type="button" onClick={() => setAddingTag(false)}>
                {tr(lang, "cancel")}
              </button>
              <button type="submit" className="primary">
                {tr(lang, "create")}
              </button>
            </div>
          </form>
        </Dialog>
      )}
      {addingCategory && (
        <Dialog title={movingFolder ? tr(lang, "moveFolder") : parentPath ? tr(lang, "newSubfolder") : "Create category"} close={() => setAddingCategory(false)}>
          <form
            className="stack"
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                const saved = movingFolder
                  ? await api<Category>(`/categories/${movingFolder.id}`, "PATCH", { parent_name: parentPath })
                  : await api<Category>("/categories", "POST", {
                      name: categoryName.trim(),
                      parent_name: parentPath,
                      ...(categoryDesc.trim() ? { description: categoryDesc.trim() } : {}),
                      ...(categoryKeywords.trim() ? { keywords: categoryKeywords.trim() } : {}),
                    });
                setAddingCategory(false);
                if (movingFolder) openFolder(folderKey(categoryPath(saved.name)));
                reload(movingFolder ? tr(lang, "folderMoved") : "Category created");
              } catch (e) {
                setCategoryError((e as Error).message);
              }
            }}
          >
            <label>
              {tr(lang, "parentFolder")}
              <select value={parentPath} onChange={(e) => setParentPath(e.target.value)}>
                <option value="">{tr(lang, "topLevel")}</option>
                {Array.from(folders.index.values()).map((node) => {
                  const path = node.path.join(" / ");
                  if (movingFolder) {
                    const key = folderKey(categoryPath(movingFolder.name));
                    if (node.key === key || node.key.startsWith(key + " / ")) return null;
                  }
                  return <option key={node.key} value={path}>{path}</option>;
                })}
              </select>
            </label>
            <label>
              {tr(lang, "folderName")}
              <input
                required
                autoFocus={!movingFolder}
                readOnly={!!movingFolder}
                maxLength={80}
                placeholder={parentPath ? "AI" : "Information Technology"}
                value={categoryName}
                onChange={(e) => setCategoryName(e.target.value)}
              />
            </label>
            {!movingFolder && <>
            <label>
              Description (optional)
              <textarea
                rows={2}
                maxLength={500}
                placeholder="Describe what belongs in this folder (used for Smart Folder matching)"
                value={categoryDesc}
                onChange={(e) => setCategoryDesc(e.target.value)}
              />
            </label>
            <label>
              Keywords (optional)
              <input
                maxLength={500}
                placeholder="AI, ChatGPT, Claude, automation"
                value={categoryKeywords}
                onChange={(e) => setCategoryKeywords(e.target.value)}
              />
            </label>
            </>}
            {categoryError && (
              <p role="alert" className="error">
                {categoryError}
              </p>
            )}
            <div className="actions">
              <button className="primary">
                <FolderPlus size={16} />
                {movingFolder ? tr(lang, "moveFolder") : tr(lang, "create")}
              </button>
            </div>
          </form>
        </Dialog>
      )}
      {settings && (
        <Dialog title="Settings" close={() => setSettings(false)}>
          <div className="profile">
            <span className="avatar">{label[0].toUpperCase()}</span>
            <div>
              <strong>{label}</strong>
              <p>{user.username ? "@" + user.username : "Telegram account"}</p>
            </div>
          </div>
          {folderSuggestions.length > 0 && (
            <div className="stack" style={{ marginTop: 12 }}>
              <strong>Suggested new folders</strong>
              {folderSuggestions.map((s) => (
                <div key={s.topic_key} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                  <span>📁 {s.name} ({s.count} bookmarks)</span>
                  <div style={{ display: "flex", gap: 6 }}>
                    <button
                      type="button"
                      className="primary"
                      onClick={async () => {
                        await api("/folder-suggestions/accept", "POST", {
                          topic_key: s.topic_key,
                          name: s.name,
                          move_bookmark_ids: s.bookmark_ids,
                        });
                        setFolderSuggestions((prev) => prev.filter((x) => x.topic_key !== s.topic_key));
                        reload(`Created folder ${s.name}`);
                      }}
                    >
                      Create
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api("/folder-suggestions/dismiss", "POST", { topic_key: s.topic_key });
                        setFolderSuggestions((prev) => prev.filter((x) => x.topic_key !== s.topic_key));
                      }}
                    >
                      Dismiss
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
          <SignInMethods onNotify={setToast} />
          <div className="actions" style={{ flexWrap: "wrap", marginTop: 12 }}>
            <button onClick={() => setDark(!dark)}>
              {dark ? <Sun size={16} /> : <Moon size={16} />}Use{" "}
              {dark ? "light" : "dark"} mode
            </button>
            <button
              type="button"
              onClick={async () => {
                try {
                  const rows = await api<NewFolderSuggestion[]>("/folder-suggestions");
                  setFolderSuggestions(rows);
                  if (!rows.length) setToast("No new folder suggestions right now");
                } catch (e) {
                  setToast((e as Error).message);
                }
              }}
            >
              Check folder suggestions
            </button>
            <button
              type="button"
              onClick={async () => {
                try {
                  await api("/recommendations/history", "DELETE");
                  setToast("Recommendation history reset");
                } catch (e) {
                  setToast((e as Error).message);
                }
              }}
            >
              Reset recommendation history
            </button>
            <button
              onClick={async () => {
                try {
                  await api("/auth/logout", "POST");
                  logout();
                } catch (e) {
                  setToast((e as Error).message);
                }
              }}
            >
              <LogOut size={16} />
              Sign out
            </button>
          </div>
        </Dialog>
      )}
      {reminderModal !== undefined && (
        <ReminderDialog
          bookmark={reminderModal}
          timezone={userTimezone}
          upcoming={upcomingReminders}
          onTimezoneSaved={(tz) => {
            setUserTimezone(tz);
            setToast(`Timezone saved (${tz})`);
          }}
          onChanged={(msg) => reload(msg)}
          onSelectBookmark={(partial) =>
            setReminderModal(
              partial
                ? ({
                    ...partial,
                    description: null,
                    domain: "",
                    source: { key: "", name: "" },
                    category_id: null,
                    is_favorite: false,
                    tags: [],
                    created_at: "",
                  } as Bookmark)
                : null,
            )
          }
          close={() => setReminderModal(undefined)}
        />
      )}
      {batchOpen && (
        <BatchSaveDialog
          categories={categories}
          onSaved={() => setRefresh((n) => n + 1)}
          close={() => setBatchOpen(false)}
        />
      )}
      {shareOpen && (
        <ShareSelectedDialog
          selectedIds={selectedIds}
          onCreated={() => {
            setToast("Share link created");
          }}
          onOpenManage={(created) => {
            if (created) setSelectedIds([]);
            setShareOpen(false);
            setManageSharesOpen(true);
          }}
          close={(created) => {
            if (created) setSelectedIds([]);
            setShareOpen(false);
          }}
        />
      )}
      {manageSharesOpen && (
        <ManageSharesDialog
          onChanged={(msg) => setToast(msg)}
          close={() => setManageSharesOpen(false)}
        />
      )}
      {topicsOpen && (
        <TopicsDialog
          categories={categories}
          onChanged={(msg) => reload(msg)}
          close={() => setTopicsOpen(false)}
        />
      )}
      {helpOpen && <HelpDialog close={() => setHelpOpen(false)} />}
      {toast && (
        <div role="status" className="toast">
          <Check size={16} />
          {toast}
        </div>
      )}
    </div>
  );
}
