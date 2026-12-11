import { useEffect, useRef, useState } from "react";
import { ExternalLink, PanelTop } from "lucide-react";
import { api, type Bookmark } from "./api";

type WebsiteDetails = { title: string; description: string; image: string | null };

export function WebsitePreview({ item, active, onStart, onStop }: {
  item: Bookmark;
  active: boolean;
  onStart: (id: number) => void;
  onStop: (id: number) => void;
}) {
  const id = item.id;
  const [preview, setPreview] = useState<WebsiteDetails | null>(null);
  const [failed, setFailed] = useState(false);
  const hover = useRef<number | undefined>(undefined);
  const trigger = useRef<HTMLButtonElement>(null);
  const panelId = `website-preview-${id}`;

  useEffect(() => () => window.clearTimeout(hover.current), []);

  useEffect(() => {
    if (!active || preview || failed) return;
    const request = new AbortController();
    api<WebsiteDetails>(`/bookmarks/${id}/page-preview`, "GET", undefined, request.signal)
      .then((result) => {
        if (!request.signal.aborted) setPreview(result);
      })
      .catch(() => {
        if (!request.signal.aborted) setFailed(true);
      });
    return () => request.abort();
  }, [active, id, preview, failed]);

  function open() {
    window.clearTimeout(hover.current);
    setFailed(false);
    onStart(id);
  }

  return (
    <div
      className="websitePreview"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse" && !active) hover.current = window.setTimeout(open, 300);
      }}
      onPointerLeave={(event) => {
        window.clearTimeout(hover.current);
        if (event.pointerType === "mouse") onStop(id);
      }}
      onKeyDown={(event) => {
        if (active && event.key === "Escape") {
          onStop(id);
          trigger.current?.focus();
        }
      }}
    >
      <button
        type="button"
        ref={trigger}
        className="websitePreviewToggle"
        aria-expanded={active}
        aria-controls={active ? panelId : undefined}
        aria-label={`${active ? "Hide page preview for" : "Preview page for"} ${item.title}`}
        onClick={() => active ? onStop(id) : open()}
      >
        <PanelTop size={14} aria-hidden="true" />
        {active ? "Hide preview" : "Preview page"}
      </button>
      {active && (
        <section className="websitePreviewPanel" id={panelId} aria-label={`Page preview for ${item.title}`}>
          {preview?.image && <img src={preview.image} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />}
          <div className="websitePreviewDetails">
            {!preview && <span role="status">{failed ? "Page preview unavailable." : "Loading page preview…"}</span>}
            {preview?.title && preview.title !== item.title && <strong>{preview.title}</strong>}
            {preview?.description && preview.description !== item.description && <p>{preview.description}</p>}
            <a href={item.url} target="_blank" rel="noreferrer">
              Open website <ExternalLink size={13} aria-hidden="true" />
            </a>
          </div>
        </section>
      )}
    </div>
  );
}
