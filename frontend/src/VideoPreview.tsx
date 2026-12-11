import { useCallback, useEffect, useRef, useState } from "react";
import { Film, Play, Square } from "lucide-react";
import { ApiError, apiResponse } from "./api";
import { PREVIEW_SECONDS, type VideoSource } from "./videoSources";

const YOUTUBE_ORIGIN = "https://www.youtube-nocookie.com";

function visibleForPreview(frame: HTMLElement, minimumWidth: number) {
  const bounds = frame.getBoundingClientRect();
  const width = Math.max(0, Math.min(bounds.right, innerWidth) - Math.max(bounds.left, 0));
  const height = Math.max(0, Math.min(bounds.bottom, innerHeight) - Math.max(bounds.top, 0));
  return bounds.width >= minimumWidth && width * height > bounds.width * bounds.height / 2;
}

export function VideoPreview({ id, source, title, originalUrl, active, onStart, onStop }: {
  id: number;
  source: VideoSource;
  title: string;
  originalUrl: string;
  active: boolean;
  onStart: (id: number) => void;
  onStop: (id: number) => void;
}) {
  const frame = useRef<HTMLDivElement>(null);
  const player = useRef<HTMLIFrameElement>(null);
  const native = useRef<HTMLVideoElement>(null);
  const hoverTimer = useRef<number | undefined>(undefined);
  const [facebookStream, setFacebookStream] = useState<string | null>(null);
  const [facebookRetried, setFacebookRetried] = useState(false);
  const [failed, setFailed] = useState(false);
  const mediaUrl = source.kind === "facebook" ? facebookStream : source.kind === "file" ? source.src : null;

  function start() {
    window.clearTimeout(hoverTimer.current);
    const usesEmbeddedPlayer = source.kind === "youtube" || source.kind === "tiktok";
    if (active || !frame.current || !visibleForPreview(frame.current, usesEmbeddedPlayer ? 200 : 0)) return;
    setFailed(false);
    setFacebookStream(null);
    setFacebookRetried(false);
    onStart(id);
  }

  useEffect(() => () => window.clearTimeout(hoverTimer.current), []);

  const failPlayback = useCallback((retry: boolean) => {
    if (retry && source.kind === "facebook" && !facebookRetried) {
      setFacebookStream(null);
      setFacebookRetried(true);
      return;
    }
    setFailed(true);
    onStop(id);
  }, [facebookRetried, id, onStop, source.kind]);

  useEffect(() => {
    if (!active || source.kind !== "facebook") return;
    const request = new AbortController();
    let clipUrl: string | undefined;
    apiResponse(`/bookmarks/${id}/preview/clip`, "GET", undefined, request.signal)
      .then((response) => response.blob())
      .then((clip) => {
        if (request.signal.aborted) return;
        clipUrl = URL.createObjectURL(clip);
        setFacebookStream(clipUrl);
      })
      .catch((error: unknown) => {
        if (!request.signal.aborted) {
          failPlayback(!(error instanceof ApiError) || error.status === 404 || error.status >= 500);
        }
      });
    return () => {
      request.abort();
      if (clipUrl) URL.revokeObjectURL(clipUrl);
    };
  }, [active, failPlayback, id, source.kind]);

  useEffect(() => {
    const video = native.current;
    if (!active || !mediaUrl || !video || typeof video.requestVideoFrameCallback !== "function") return;
    let handle: number;
    const checkFrame: VideoFrameRequestCallback = (_, { mediaTime }) => {
      if (mediaTime >= PREVIEW_SECONDS) {
        video.pause();
        onStop(id);
      } else {
        handle = video.requestVideoFrameCallback(checkFrame);
      }
    };
    handle = video.requestVideoFrameCallback(checkFrame);
    return () => video.cancelVideoFrameCallback(handle);
  }, [active, id, mediaUrl, onStop]);

  useEffect(() => {
    if (!active || !frame.current) return;
    const stop = () => onStop(id);
    let started = false;
    // This bounds failed or stalled loads. The playback clock ends a normal preview.
    const timeout = window.setTimeout(() => {
      if (!started && !native.current?.currentTime) setFailed(true);
      stop();
    }, 15000);
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.intersectionRatio <= 0.5) stop();
    }, { threshold: 0.5 });
    observer.observe(frame.current);

    function handleKey(event: KeyboardEvent) {
      if (event.key === "Escape") stop();
    }
    function stopWhenHidden() {
      if (document.hidden) stop();
    }
    function onPlayerMessage(event: MessageEvent) {
      if (event.source !== player.current?.contentWindow) return;
      if (source.kind === "youtube" && event.origin === YOUTUBE_ORIGIN) {
        let signal;
        try {
          signal = typeof event.data === "string" ? JSON.parse(event.data) : event.data;
        } catch {
          return;
        }
        if (signal?.event === "onError" || signal?.event === "onAutoplayBlocked") {
          setFailed(true);
          stop();
        }
        const state = signal?.event === "onStateChange" ? signal.info : signal?.info?.playerState;
        const currentTime = signal?.info?.currentTime;
        if (state === 1 || (typeof currentTime === "number" && currentTime > 0)) started = true;
        if ((state === 0 && started) || (typeof currentTime === "number" && currentTime >= PREVIEW_SECONDS)) stop();
        return;
      }
      if (source.kind !== "tiktok" || event.origin !== "https://www.tiktok.com" || !event.data?.["x-tiktok-player"]) return;
      const { type, value } = event.data;
      if (type === "onStateChange" && value === 1) started = true;
      if (type === "onCurrentTime" && typeof value?.currentTime === "number" && value.currentTime >= PREVIEW_SECONDS) stop();
      if (type === "onStateChange" && value === 0) stop();
      if (type === "onPlayerError" || type === "onError") {
        setFailed(true);
        stop();
      }
    }
    document.addEventListener("keydown", handleKey);
    document.addEventListener("visibilitychange", stopWhenHidden);
    window.addEventListener("message", onPlayerMessage);
    return () => {
      observer.disconnect();
      window.clearTimeout(timeout);
      document.removeEventListener("keydown", handleKey);
      document.removeEventListener("visibilitychange", stopWhenHidden);
      window.removeEventListener("message", onPlayerMessage);
    };
  }, [active, id, onStop, source.kind]);

  function subscribeToYouTube(frame: HTMLIFrameElement) {
    if (source.kind !== "youtube") return;
    const send = (message: object) => frame.contentWindow?.postMessage(
      JSON.stringify({ ...message, id, channel: "widget" }), YOUTUBE_ORIGIN,
    );
    send({ event: "listening" });
    for (const event of ["onStateChange", "onError", "onAutoplayBlocked"]) {
      send({ event: "command", func: "addEventListener", args: [event] });
    }
  }

  return (
    <div className="videoPreview"
      onPointerEnter={(event) => {
        if (event.pointerType === "mouse" && !active && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          hoverTimer.current = window.setTimeout(start, 250);
        }
      }}
      onPointerLeave={(event) => {
        window.clearTimeout(hoverTimer.current);
        if (event.pointerType === "mouse") onStop(id);
      }}
    >
      <div className="videoFrame" ref={frame}>
        {source.idlePlayer && (
          <iframe src={source.idlePlayer} title={`Reel cover for ${title}`} hidden={active}
            loading="lazy" inert referrerPolicy="strict-origin-when-cross-origin" />
        )}
        {!active && source.idlePlayer ? (
            <button type="button" className="videoCoverButton" onClick={start}
              aria-label={`Play five-second preview for ${title}`}>
              <Play size={25} aria-hidden="true" />
            </button>
        ) : !active ? (
          <>
            <Film size={32} aria-hidden="true" />
            {source.poster && <img src={source.poster} alt="" loading="lazy" referrerPolicy="no-referrer" />}
          </>
        ) : mediaUrl ? (
          <video
            ref={native}
            src={mediaUrl}
            title={title}
            autoPlay
            muted
            playsInline
            onTimeUpdate={(event) => {
              if (event.currentTarget.currentTime >= PREVIEW_SECONDS) {
                event.currentTarget.pause();
                onStop(id);
              }
            }}
            onEnded={() => onStop(id)}
            onError={() => failPlayback(false)}
          />
        ) : source.kind === "facebook" ? (
          <span role="status">Loading preview…</span>
        ) : (
          <iframe
            ref={player}
            src={source.kind === "youtube" ? `${source.src}&enablejsapi=1&origin=${encodeURIComponent(location.origin)}` : source.src}
            onLoad={(event) => subscribeToYouTube(event.currentTarget)}
            title={`Video preview for ${title}`}
            allow="autoplay; encrypted-media; picture-in-picture"
            referrerPolicy="strict-origin-when-cross-origin"
          />
        )}
      </div>
      <div className="videoControls">
        <button type="button" aria-label={`${active ? "Stop preview for" : "Play preview for"} ${title}`}
          onClick={() => {
            window.clearTimeout(hoverTimer.current);
            if (active) onStop(id);
            else start();
          }}>
          {active ? <Square size={13} aria-hidden="true" /> : <Play size={14} aria-hidden="true" />}
          {active ? "Stop preview" : "Play preview"}
        </button>
        <span>{`0:0${PREVIEW_SECONDS}`}</span>
      </div>
      {failed && <p role="status" className="videoNotice">Preview unavailable. <a href={originalUrl} target="_blank" rel="noreferrer">Open original video</a></p>}
    </div>
  );
}
