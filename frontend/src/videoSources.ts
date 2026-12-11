export const PREVIEW_SECONDS = 5;

export type VideoSource = {
  kind: "youtube" | "tiktok" | "facebook" | "file";
  src: string;
  poster?: string;
  idlePlayer?: string;
};

const youtubeHosts = new Set([
  "youtube.com", "www.youtube.com", "m.youtube.com", "www.youtube-nocookie.com",
]);

export function videoPreview(link: string): VideoSource | null {
  let url: URL;
  try {
    url = new URL(link);
  } catch {
    return null;
  }
  if (!/^https?:$/.test(url.protocol) || url.username || url.password) return null;

  const host = url.hostname.replace(/\.$/, "");
  const [, path, id] = url.pathname.split("/");
  if (host === "youtu.be" || youtubeHosts.has(host)) {
    const videoId = host === "youtu.be"
      ? path
      : path === "watch"
        ? url.searchParams.get("v")
        : ["shorts", "embed", "live"].includes(path) ? id : null;
    if (!videoId || !/^[\w-]{11}$/.test(videoId)) return null;
    const params = new URLSearchParams({
      autoplay: "1", mute: "1", playsinline: "1", end: String(PREVIEW_SECONDS),
    });
    return {
      kind: "youtube",
      src: `https://www.youtube-nocookie.com/embed/${videoId}?${params}`,
      poster: `https://i.ytimg.com/vi/${videoId}/hqdefault.jpg`,
    };
  }

  if (["www.facebook.com", "facebook.com", "m.facebook.com", "web.facebook.com"].includes(host)) {
    const reel = url.pathname.match(/^\/reels?\/(\d+)\/?$/);
    if (!reel) return null;
    const params = new URLSearchParams({
      href: `https://www.facebook.com/reel/${reel[1]}/`,
      autoplay: "true", show_text: "false",
    });
    const src = `https://www.facebook.com/plugins/video.php?${params}`;
    params.set("autoplay", "false");
    return { kind: "facebook", src, idlePlayer: `https://www.facebook.com/plugins/video.php?${params}` };
  }

  if (["www.tiktok.com", "tiktok.com", "m.tiktok.com"].includes(host)) {
    const post = url.pathname.match(/^\/@[^/]+\/video\/(\d{8,24})\/?$/);
    if (!post) return null;
    return {
      kind: "tiktok",
      src: `https://www.tiktok.com/player/v1/${post[1]}?autoplay=1&force_muted=1&loop=0`,
    };
  }

  if (!/\.(mp4|webm|ogv|ogg)$/i.test(url.pathname)) return null;
  url.hash = "";
  return { kind: "file", src: url.href };
}
