import { useEffect, useId, useState, type FormEvent } from "react";
import { Sparkles } from "lucide-react";
import { api, parseTags, type Category, type Bookmark } from "./api";
import { Dialog, useDebounce } from "./common";
export function Editor({
  item,
  categories,
  close,
  saved,
}: {
  item: Bookmark | null;
  categories: Category[];
  close: () => void;
  saved: () => void;
}) {
  const titleLabel = useId();
  const [url, setUrl] = useState(item?.url ?? ""),
    [title, setTitle] = useState(item?.title ?? ""),
    [description, setDescription] = useState(item?.description ?? ""),
    [category, setCategory] = useState(item ? String(item.category_id ?? "") : "auto"),
    [tags, setTags] = useState(item?.tags.map((t) => t.name).join(", ") ?? "");
  const [suggestions, setSuggestions] = useState<Category[]>([]),
    [reanalyzing, setReanalyzing] = useState(false),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const delayed = useDebounce(url);
  const delayedTitle = useDebounce(title);
  useEffect(() => {
    let active = true;
    setSuggestions([]);
    if (/^https?:\/\//i.test(delayed)) {
      const params = new URLSearchParams({ url: delayed });
      if (delayedTitle.trim()) params.set("title", delayedTitle.trim());
      api<Category[]>("/suggestions?" + params.toString())
        .then((rows) => {
          if (active) setSuggestions(rows);
        })
        .catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [delayed, delayedTitle]);

  async function reanalyze() {
    if (!item) return;
    setReanalyzing(true);
    setError("");
    try {
      const result = await api<{
        recommendations: { category: Category; reason: string }[];
        suggested_tags: string[];
        summary: string;
      }>(`/bookmarks/${item.id}/reanalyze`, "POST");
      setSuggestions(
        result.recommendations.map((r) => ({ ...r.category, reason: r.reason })),
      );
      if (result.suggested_tags.length && !tags.trim()) {
        setTags(result.suggested_tags.join(", "));
      }
      if (result.summary && !description.trim()) {
        setDescription(result.summary);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setReanalyzing(false);
    }
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const data = {
        url: url.trim(),
        title: title.trim(),
        description: description.trim(),
        ...(category !== "auto" && (!item || category !== String(item.category_id ?? ""))
          ? { category_id: category ? Number(category) : null }
          : {}),
        tags: parseTags(tags),
      };
      await api(
        item ? "/bookmarks/" + item.id : "/bookmarks",
        item ? "PATCH" : "POST",
        data,
      );
      saved();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog title={item ? "Edit bookmark" : "Add bookmark"} close={close}>
      <form onSubmit={submit} className="stack">
        <label>
          URL
          <input
            autoFocus
            required
            type="url"
            placeholder="https://example.com"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </label>
        <label>
          <span id={titleLabel}>Title</span>
          <textarea
            aria-labelledby={titleLabel}
            rows={3}
            placeholder="Use the video or page title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
        </label>
        <label>
          Category
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
          >
            {!item && <option value="auto">Automatic</option>}
            <option value="">Uncategorized</option>
            {categories.filter((c) => !c.site_key || c.id === item?.category_id).map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        {suggestions.length > 0 && (
          <div className="suggest">
            <span>
              <Sparkles size={14} /> Suggested
            </span>
            {suggestions.map((c) => (
              <button
                type="button"
                key={c.id}
                title={c.reason}
                onClick={() => setCategory(String(c.id))}
              >
                {c.name}
              </button>
            ))}
            {suggestions[0]?.reason && (
              <small style={{ width: "100%", opacity: 0.8 }}>{suggestions[0].reason}</small>
            )}
          </div>
        )}
        {item && (
          <button type="button" onClick={reanalyze} disabled={reanalyzing}>
            <Sparkles size={14} /> {reanalyzing ? "Reanalyzing…" : "Reanalyze bookmark"}
          </button>
        )}
        <label>
          Tags
          <input
            placeholder="Separate tags with commas"
            value={tags}
            onChange={(e) => setTags(e.target.value)}
          />
        </label>
        <label>
          Notes
          <textarea
            rows={3}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <div className="actions">
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button className="primary" disabled={busy}>
            {busy ? "Saving…" : item ? "Save changes" : "Save bookmark"}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
