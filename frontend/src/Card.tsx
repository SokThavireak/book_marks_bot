import { useEffect, useRef, useState } from "react";
import {
  Star,
  MoreHorizontal,
  Globe,
  Code2,
  PenTool,
  BriefcaseBusiness,
  GraduationCap,
  Newspaper,
  Play,
  ShoppingBag,
  Cpu,
  Layers,
  ExternalLink,
  Copy,
  Pencil,
  Folder,
  Trash2,
  CalendarDays,
  Clock,
} from "lucide-react";
import { type Bookmark, type Category } from "./api";
import { categoryPath, folderKey } from "./categoryFolders";
import { VideoPreview } from "./VideoPreview";
import { WebsitePreview } from "./WebsitePreview";
import { videoPreview } from "./videoSources";
const themes = [
  { match: /github|stackoverflow|programming/i, icon: Code2, color: "violet" },
  { match: /figma|design/i, icon: PenTool, color: "rose" },
  { match: /openai|intelligence|technology/i, icon: Cpu, color: "mint" },
  { match: /business|finance|hbr/i, icon: BriefcaseBusiness, color: "orange" },
  { match: /youtube|entertainment/i, icon: Play, color: "rose" },
  { match: /education|coursera/i, icon: GraduationCap, color: "blue" },
  { match: /news|reuters/i, icon: Newspaper, color: "orange" },
  { match: /amazon|shopping/i, icon: ShoppingBag, color: "orange" },
  { match: /notion|productivity/i, icon: Layers, color: "violet" },
];
export function Card({
  item,
  category,
  selected,
  onToggleSelect,
  reminderTime,
  onRemind,
  onOpenFolder,
  onFilterSource,
  onFilterTag,
  onFavorite,
  onEdit,
  onDelete,
  notify,
  previewActive,
  startPreview,
  stopPreview,
}: {
  item: Bookmark;
  category?: Category;
  selected?: boolean;
  onToggleSelect?: () => void;
  reminderTime?: string;
  onRemind?: () => void;
  onOpenFolder: (key: string) => void;
  onFilterSource: (key: string) => void;
  onFilterTag: (id: string) => void;
  onFavorite: () => void;
  onEdit: () => void;
  onDelete: () => void;
  notify: (s: string) => void;
  previewActive: boolean;
  startPreview: (id: number) => void;
  stopPreview: (id: number) => void;
}) {
  const [menu, setMenu] = useState(false),
    ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!menu) return;
    function outside(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setMenu(false);
    }
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") setMenu(false);
    }
    document.addEventListener("click", outside);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("click", outside);
      document.removeEventListener("keydown", escape);
    };
  }, [menu]);
  const theme = themes.find((t) =>
    t.match.test(item.domain + " " + (category?.name ?? "")),
  ) ?? { icon: Globe, color: "blue" };
  const Icon = theme.icon;
  const date = new Date(item.created_at);
  const video = videoPreview(item.url);
  const folderPath = category ? categoryPath(category.name) : [];
  return (
    <article className={"card " + theme.color + (selected ? " cardSelected" : "")}>
      <div className="cardtop">
        {onToggleSelect && (
          <input
            type="checkbox"
            className="cardCheck"
            checked={Boolean(selected)}
            onChange={onToggleSelect}
            aria-label={"Select " + item.title}
          />
        )}
        <span className="siteicon">
          <Icon size={21} />
        </span>
        <button
          className="domain"
          type="button"
          title={item.domain}
          onClick={() => onFilterSource(item.source.key)}
        >
          {item.source.name}
        </button>
        <button
          className={"icon star " + (item.is_favorite ? "on" : "")}
          onClick={onFavorite}
          aria-label={
            (item.is_favorite ? "Remove favorite " : "Favorite ") + item.title
          }
          aria-pressed={item.is_favorite}
        >
          <Star size={16} fill={item.is_favorite ? "currentColor" : "none"} />
        </button>
        <div ref={ref} className="menuwrap">
          <button
            className="icon"
            aria-expanded={menu}
            aria-label={"More options for " + item.title}
            onClick={() => setMenu(!menu)}
          >
            <MoreHorizontal size={18} />
          </button>
          {menu && (
            <div className="menu" onClick={() => setMenu(false)}>
              <a href={item.url} target="_blank" rel="noreferrer">
                <ExternalLink />
                Open link
              </a>
              <button
                onClick={() =>
                  !navigator.clipboard
                    ? notify("Copy the URL from the bookmark link")
                    : navigator.clipboard
                        .writeText(item.url)
                        .then(() => notify("Link copied"))
                        .catch(() => notify("Could not copy this link"))
                }
              >
                <Copy />
                Copy link
              </button>
              <button onClick={onEdit}>
                <Pencil />
                Edit bookmark
              </button>
              <button onClick={onEdit}>
                <Folder />
                Change category
              </button>
              {onRemind && (
                <button onClick={onRemind}>
                  <Clock />
                  Read later
                </button>
              )}
              <button className="danger" onClick={onDelete}>
                <Trash2 />
                Delete bookmark
              </button>
            </div>
          )}
        </div>
      </div>
      <div className="cardbody">
        {video && (
          <VideoPreview
            key={video.src}
            id={item.id}
            source={video}
            title={item.title}
            originalUrl={item.url}
            active={previewActive}
            onStart={startPreview}
            onStop={stopPreview}
          />
        )}
        <h3>
          <a href={item.url} target="_blank" rel="noreferrer">
            {item.title}
          </a>
        </h3>
        <a className="url" href={item.url} target="_blank" rel="noreferrer">
          {item.url.replace(/^https?:\/\//, "")}
        </a>
        {item.description && <p>{item.description}</p>}
        {!video && (
          <WebsitePreview
            key={item.url}
            item={item}
            active={previewActive}
            onStart={startPreview}
            onStop={stopPreview}
          />
        )}
      </div>
      <div className="chips">
        {category ? (
          <button
            className="chip"
            type="button"
            title={category.name}
            onClick={() => onOpenFolder(folderKey(folderPath))}
          >
            <Folder size={12} aria-hidden="true" />
            {folderPath.at(-1)}
          </button>
        ) : (
          <span className="chip">
            <i />
            Uncategorized
          </span>
        )}
        {item.tags.map((t) => (
          <button type="button" className="tag" key={t.id} onClick={() => onFilterTag(String(t.id))}>
            #{t.name}
          </button>
        ))}
        <button
          type="button"
          className="tag addTagBtn"
          aria-label={`Add tag to ${item.title}`}
          onClick={onEdit}
        >
          + Tag
        </button>
      </div>
      <footer>
        <span className="cardDate">
          <CalendarDays size={13} />
          <time dateTime={item.created_at}>
            {date.toLocaleDateString(undefined, {
              month: "short",
              day: "numeric",
              year: "numeric",
            })}
          </time>
        </span>
        {onRemind && (
          <button
            type="button"
            className={"cardRemindBtn" + (reminderTime ? " active" : "")}
            onClick={onRemind}
            title={reminderTime ? `Scheduled: ${reminderTime}` : "Set a reminder"}
            aria-label={"Read later for " + item.title}
          >
            <Clock size={13} aria-hidden="true" />
            <span>{reminderTime ? "Reminder set" : "Read later"}</span>
          </button>
        )}
      </footer>
    </article>
  );
}
