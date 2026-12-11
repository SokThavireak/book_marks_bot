import { expect, it } from "vitest";
import { videoPreview } from "./videoSources";

it.each([
  "https://www.youtube.com/watch?v=oU9MgKC4vCg&si=example",
  "https://youtu.be/oU9MgKC4vCg",
  "https://m.youtube.com/shorts/oU9MgKC4vCg",
])("plays the first five seconds of a YouTube link (%s)", (url) => {
  const preview = videoPreview(url);
  expect(preview).toMatchObject({ kind: "youtube" });
  const source = new URL(preview!.src);
  expect(source.origin).toBe("https://www.youtube-nocookie.com");
  expect(source.pathname).toBe("/embed/oU9MgKC4vCg");
  expect(source.searchParams.get("end")).toBe("5");
  expect(source.searchParams.get("mute")).toBe("1");
});

it("recognizes saved Facebook reels and strips share tracking from the embed", () => {
  const preview = videoPreview("https://www.facebook.com/reel/1809163560392876?tracking=example");
  expect(preview?.kind).toBe("facebook");
  const embed = new URL(preview!.src);
  expect(embed.origin + embed.pathname).toBe("https://www.facebook.com/plugins/video.php");
  expect(embed.searchParams.get("href")).toBe("https://www.facebook.com/reel/1809163560392876/");
  expect(embed.searchParams.get("autoplay")).toBe("true");
});

it("recognizes a TikTok video post and a direct media URL", () => {
  expect(videoPreview("https://www.tiktok.com/@creator/video/6718335390845095173")).toMatchObject({
    kind: "tiktok",
    src: expect.stringContaining("force_muted=1"),
  });
  expect(videoPreview("https://cdn.example.org/sample.MP4?download=1#t=80")).toEqual({
    kind: "file",
    src: "https://cdn.example.org/sample.MP4?download=1",
  });
});

it.each([
  "https://www.youtube.com/@creator",
  "https://www.tiktok.com/@creator",
  "https://www.facebook.com/share/v/example",
  "https://youtube.com.example.org/watch?v=oU9MgKC4vCg",
  "ftp://cdn.example.org/sample.mp4",
  "javascript:alert(1)",
])("keeps unsupported URLs as ordinary links (%s)", (url) => {
  expect(videoPreview(url)).toBeNull();
});
