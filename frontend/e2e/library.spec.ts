import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("creates and moves a nested topic folder", async ({ page }, info) => {
  const id = info.project.name === "Mobile" ? 851 : 852;
  execFileSync(process.env.BOOKMARK_TEST_PYTHON!, ["-c", `
from app import auth, service
from app.db import SessionLocal
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${id})
    service.create_category(db, user.id, "Information Technology")
    assert auth.set_up_password(db, auth.issue_token(db, user.id), "folders${id}", "correct horse battery staple")
`]);
  await page.goto("/");
  await page.getByLabel("Username").fill(`folders${id}`);
  await page.getByLabel("Password", { exact: true }).fill("correct horse battery staple");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  if (info.project.name === "Mobile") await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("button", { name: "Information Technology", exact: true }).click();
  await page.getByRole("button", { name: "New subfolder" }).click();
  const dialog = page.getByRole("dialog");
  await expect(dialog.getByLabel("Parent folder")).toHaveValue("Information Technology");
  await dialog.getByLabel("Folder name").fill("AI");
  await dialog.getByRole("button", { name: "Create", exact: true }).click();
  await page.getByRole("region", { name: "Subfolders" }).getByRole("button", { name: "AI" }).click();
  await page.getByRole("button", { name: "Move folder" }).click();
  await dialog.getByLabel("Parent folder").selectOption({ label: "Top level" });
  await dialog.getByRole("button", { name: "Move folder" }).click();
  await expect(page.getByText("Folder moved", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "AI", exact: true })).toBeVisible();
});

test("keeps the Telegram Web dashboard updated while its stats request is slow", async ({ page }, info) => {
  const userId = info.project.name === "Mobile" ? 711 : 712;
  const username = `telegram${userId}`;
  const password = "correct horse battery staple";
  execFileSync(process.env.BOOKMARK_TEST_PYTHON!, ["-c", `
from app import auth, service
from app.db import SessionLocal
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${userId})
    assert auth.set_up_password(db, auth.issue_token(db, user.id), ${JSON.stringify(username)}, ${JSON.stringify(password)})
`]);
  const telegramUrl = "https://web.telegram.org/";
  const dashboardOrigin = "https://bookmark.test";
  let pauseStats = false;
  const statsPaused = Promise.withResolvers<void>();
  const resumeStats = Promise.withResolvers<void>();
  await page.route(`${dashboardOrigin}/**`, async route => {
    const url = new URL(route.request().url());
    if (pauseStats && url.pathname === "/api/v1/stats") {
      statsPaused.resolve();
      await resumeStats.promise;
    }
    const response = await route.fetch({ url: `http://127.0.0.1:8176${url.pathname}${url.search}` });
    await route.fulfill({ response });
  });
  await page.route(telegramUrl, route => route.fulfill({
    contentType: "text/html",
    body: `<iframe title="Smart Bookmark" src="${dashboardOrigin}/telegram"></iframe>`,
  }));
  await page.goto(telegramUrl);
  const dashboard = page.frameLocator('iframe[title="Smart Bookmark"]');
  await dashboard.getByLabel("Username").fill(username);
  await dashboard.getByLabel("Password", { exact: true }).fill(password);
  await dashboard.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(dashboard.getByRole("heading", { name: "All bookmarks" })).toBeVisible();
  await page.reload();
  await expect(dashboard.getByRole("heading", { name: "All bookmarks" })).toBeVisible();
  expect(page.context().pages()).toHaveLength(1);
  await expect(dashboard.getByRole("heading", { name: "Your bookmarks will appear here" })).toBeVisible();
  await expect(dashboard.getByText("Total bookmarks").locator("..").locator("strong")).toHaveText("0");

  pauseStats = true;
  try {
    const lastBookmarkResponse = page.waitForResponse(response => new URL(response.url()).pathname === "/api/v1/bookmarks");
    await dashboard.locator("body").evaluate(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await statsPaused.promise;
    expect((await (await lastBookmarkResponse).json()).total).toBe(0);
    execFileSync(process.env.BOOKMARK_TEST_PYTHON!, ["-c", `
from app import bot, service
from app.db import SessionLocal
bot.fetch_metadata = lambda url: bot.PageMetadata("Fresh Telegram link")
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${userId})
    assert "Link saved!" in bot.dispatch(db, user.id, "capture", "", "https://example.org/telegram-live", []).text
`]);
    await expect(dashboard.getByRole("heading", { name: "Fresh Telegram link" })).toBeVisible({ timeout: 6500 });
  } finally {
    pauseStats = false;
    resumeStats.resolve();
  }
});

test("updates the open dashboard after a Telegram capture", async ({ page }, info) => {
  const python = process.env.BOOKMARK_TEST_PYTHON!;
  const telegramId = info.project.name === "Mobile" ? 701 : 702;
  await page.route("**/api/v1/bookmarks/*/page-preview", route =>
    route.fulfill({ json: {
      title: "Public reference page",
      description: "A readable summary of the saved website.",
      image: "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAADElEQVR4nGMQi90LAAG9ATG+mr8DAAAAAElFTkSuQmCC",
    } }),
  );
  const sampleVideo = execFileSync(python, ["-c", `
import subprocess
from app.video_reader import _ffmpeg
subprocess.run([_ffmpeg(), '-v', 'error', '-f', 'lavfi', '-i', 'color=c=blue:s=220x220:r=10:d=8',
    '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-movflags', '+frag_keyframe+empty_moov', '-f', 'mp4', 'pipe:1'],
    check=True)
`]);
  await page.route("https://www.facebook.com/plugins/video.php?**", route =>
    route.fulfill({contentType: "text/html", body: "<p>Public Reel</p>"}));
  let facebookPreviewRequests = 0;
  await page.route("**/api/v1/bookmarks/*/preview/clip", route => {
    facebookPreviewRequests += 1;
    if (facebookPreviewRequests === 1) return route.fulfill({ status: 404 });
    return route.fulfill({ contentType: "video/mp4", body: sampleVideo });
  });
  await page.route("https://**.fbcdn.net/**", route => route.abort("blockedbyclient"));
  await page.route("https://i.ytimg.com/**", (route) => route.fulfill({ status: 204 }));
  await page.route("https://www.youtube-nocookie.com/embed/**", (route) => route.fulfill({
    contentType: "text/html",
    body: `<button onclick="for(const state of [1,0]) parent.postMessage(JSON.stringify({event:'onStateChange',info:state}),'http://localhost:8176')">Finish preview</button>`,
  }));
  await page.route("https://www.tiktok.com/player/v1/**", (route) => route.fulfill({
    contentType: "text/html",
    body: `<button onclick="parent.postMessage({'x-tiktok-player':true,type:'onCurrentTime',value:{currentTime:5}},'http://localhost:8176')">Skip to five seconds</button>`,
  }));
  const demoToken = execFileSync(python, ["-m", "app.demo", "--token-only"], {
    encoding: "utf8",
  }).trim();
  await page.goto("http://localhost:8176/#token=" + demoToken);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("button", { name: "Profile for Demo" })).toBeVisible();
  await page.goto("http://localhost:8176/login");
  await expect(page.getByRole("heading", { name: "Sign in to Smart Bookmark" })).toBeVisible();
  await page.getByRole("button", { name: "Sign up" }).click();
  await expect(page.getByText("/create_account", { exact: true })).toBeVisible();
  const setupLink = execFileSync(
    python,
    ["-c", `
import os
from app.bot import dispatch
from app.db import SessionLocal
from app.service import get_or_create_user
os.environ["DASHBOARD_URL"] = "http://localhost:8176"
with SessionLocal() as db:
    user = get_or_create_user(db, ${telegramId})
    print(dispatch(db, user.id, "create_account", "", "", []).rows[0][0].url)
`],
    { encoding: "utf8" },
  ).trim();
  await page.goto(setupLink);
  await expect(page.getByRole("heading", { name: "Create your account" })).toBeVisible();
  const beforeConfirmation = await page.request.get("http://localhost:8176/api/v1/auth/me");
  expect((await beforeConfirmation.json()).first_name).toBe("Demo");
  const username = `reader${telegramId}`;
  const password = "correct horse battery staple";
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByLabel("Confirm password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "All bookmarks" })).toBeVisible();
  await expect(page).toHaveURL("http://localhost:8176/");
  await expect(page.getByRole("button", { name: `Profile for ${username}` })).toBeVisible();
  execFileSync(python, ["-c", `
from app import bot, service
from app.db import SessionLocal
bot.fetch_metadata = lambda url: bot.PageMetadata("New Telegram video")
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${telegramId})
    ai = service.create_category(db, user.id, "Information Technology / Artificial Intelligence")
    service.create_category(db, user.id, "Information Technology / Design")
    service.create_bookmark(db, user.id, "https://example.org/same-topic", title="Another source with the same topic", category_id=ai["id"], tags=["reference"])
    service.create_bookmark(db, user.id, "https://www.facebook.com/example", title="Unfiled Facebook post", category_id=None)
    response = bot.dispatch(db, user.id, "capture", "", "https://youtu.be/oU9MgKC4vCg", [])
    assert "New Telegram video" in response.text
    service.create_bookmark(db, user.id, "https://www.tiktok.com/@creator/video/6718335390845095173", title="Public TikTok clip")
    service.create_bookmark(db, user.id, "https://www.facebook.com/reel/1809163560392876", title="Facebook coding Reel", category_id=ai["id"], tags=["demo", "tutorial"])
    service.create_bookmark(db, user.id, "https://example.org/reference", title="Plain reference")
`]);
  await expect(
    page.getByRole("heading", { name: "New Telegram video" }),
  ).toBeVisible({ timeout: 10000 });
  const previewsInsideCards = await page.locator(".videoFrame").evaluateAll((frames) =>
    frames.every((frame) => {
      const bounds = frame.getBoundingClientRect();
      const card = frame.closest("article")!.getBoundingClientRect();
      return bounds.left >= card.left && bounds.right <= card.right && bounds.height >= 200;
    }),
  );
  expect(previewsInsideCards).toBe(true);
  if (info.project.name === "Desktop") {
    const plain = await page.getByRole("article").filter({ hasText: "Plain reference" }).boundingBox();
    const video = await page.getByRole("article").filter({ hasText: "Facebook coding Reel" }).boundingBox();
    expect(plain!.y).toBe(video!.y);
    expect(plain!.height).toBeLessThan(video!.height);
  }
  const pagePreviewButton = page.getByRole("button", { name: "Preview page for Plain reference" });
  const websitePanel = page.getByRole("region", { name: "Page preview for Plain reference" });
  await expect(websitePanel).toHaveCount(0);
  if (info.project.name === "Mobile") await pagePreviewButton.tap();
  else await pagePreviewButton.hover();
  await expect(websitePanel.getByText("Public reference page")).toBeVisible();
  await expect(websitePanel.getByText("A readable summary of the saved website.")).toBeVisible();
  await expect(websitePanel.locator("img")).toBeVisible();
  await expect(websitePanel.getByRole("link", { name: "Open website" })).toHaveAttribute("href", "https://example.org/reference");
  await page.getByRole("button", { name: "Hide page preview for Plain reference" }).press("Escape");
  await expect(websitePanel).toHaveCount(0);
  const youtubeFrame = page.locator('iframe[title="Video preview for New Telegram video"]');
  await expect(youtubeFrame).toHaveCount(0);
  const embedRequest = page.waitForRequest("https://www.youtube-nocookie.com/embed/**");
  const youtubePlay = page.getByRole("button", { name: "Play preview for New Telegram video" });
  if (info.project.name === "Mobile") {
    await youtubePlay.scrollIntoViewIfNeeded();
    await youtubePlay.tap();
  } else {
    const poster = page.getByRole("article").filter({ hasText: "New Telegram video" }).locator(".videoFrame");
    await poster.scrollIntoViewIfNeeded();
    await poster.hover();
  }
  const request = await embedRequest;
  expect(new URL(request.url()).searchParams.get("end")).toBe("5");
  expect(request.headers().referer).toBe("http://localhost:8176/");
  await expect(youtubeFrame).toBeVisible();
  if (info.project.name === "Mobile")
    await page.getByRole("button", { name: "Stop preview for New Telegram video" }).tap();
  else await page.getByRole("heading", { name: "All bookmarks" }).hover();
  await expect(youtubeFrame).toHaveCount(0);
  await youtubePlay.scrollIntoViewIfNeeded();
  await youtubePlay.press("Enter");
  await youtubeFrame.contentFrame().getByRole("button", { name: "Finish preview" }).click();
  await expect(youtubeFrame).toHaveCount(0);

  const tiktokPlay = page.getByRole("button", { name: "Play preview for Public TikTok clip" });
  await tiktokPlay.scrollIntoViewIfNeeded();
  // The preview control works with a keyboard as well as a pointer.
  await tiktokPlay.press("Enter");
  const tiktokFrame = page.locator('iframe[title="Video preview for Public TikTok clip"]');
  await expect(tiktokFrame).toBeVisible();
  await tiktokFrame.contentFrame().getByRole("button", { name: "Skip to five seconds" }).click();
  await expect(tiktokFrame).toHaveCount(0);
  const facebookCard = page.getByRole("article").filter({hasText: "Facebook coding Reel"});
  const cover = facebookCard.locator('iframe[title="Reel cover for Facebook coding Reel"]');
  await expect(cover).toBeVisible();
  const reelVideo = facebookCard.locator("video");
  if (info.project.name === "Desktop") {
    await facebookCard.locator(".videoFrame").evaluate((node) => { node.style.inlineSize = "180px"; });
    await facebookCard.getByRole("button", { name: "Play five-second preview for Facebook coding Reel" }).hover();
    await expect.poll(() => reelVideo.evaluate((node: HTMLVideoElement) => node.currentTime)).toBeGreaterThan(0);
    await page.getByRole("heading", { name: "All bookmarks" }).hover();
    await expect(cover).toBeVisible();
  }
  await facebookCard.getByRole("button", {name: "Play preview for Facebook coding Reel"}).press("Enter");
  await expect(reelVideo).toBeVisible();
  await expect.poll(() => reelVideo.evaluate((node: HTMLVideoElement) => node.currentTime)).toBeGreaterThan(0);
  await expect(cover).toBeVisible({timeout: 8000});
  expect(facebookPreviewRequests).toBe(info.project.name === "Desktop" ? 3 : 2);
  if (info.project.name === "Mobile") await page.getByRole("button", { name: "Open navigation" }).click();
  const folders = page.getByRole("navigation", { name: "Topic folders" });
  await expect(folders.getByRole("button", { name: "Facebook", exact: true })).toHaveCount(0);
  await folders.getByRole("button", { name: "Information Technology", exact: true }).click();
  const subfolders = page.getByRole("region", { name: "Subfolders" });
  await expect(page.getByRole("heading", { name: "Information Technology", exact: true })).toBeVisible();
  await expect(facebookCard).toHaveCount(0);
  await subfolders.getByRole("button", { name: "Artificial Intelligence", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Artificial Intelligence", exact: true })).toBeVisible();
  await expect(facebookCard.getByText("Facebook", { exact: true })).toBeVisible();
  await expect(facebookCard.getByText("Artificial Intelligence", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Plain reference" })).toHaveCount(0);
  const crossSource = page.getByRole("heading", { name: "Another source with the same topic" });
  await expect(crossSource).toBeVisible();
  await facebookCard.getByRole("button", { name: "#tutorial" }).click();
  await expect(crossSource).toHaveCount(0);
  await expect(facebookCard).toBeVisible();
  await page.getByLabel("Filter by platform").selectOption({label: "Facebook"});
  await page.getByLabel("Filter by tag").selectOption({label: "reference"});
  await expect(facebookCard).toHaveCount(0);
  await expect(crossSource).toHaveCount(0);
  await page.getByLabel("Filter by platform").selectOption("");
  await expect(crossSource).toBeVisible();
  await page.getByRole("navigation", { name: "Folder path" })
    .getByRole("button", { name: "Information Technology", exact: true }).click();
  await expect(subfolders.getByRole("button", { name: "Artificial Intelligence", exact: true })).toBeVisible();
  await page.getByRole("button", { name: `Profile for ${username}` }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  execFileSync(python, ["-c", `
from app import bot, service
from app.db import SessionLocal
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${telegramId})
    assert "signed out" in bot.dispatch(db, user.id, "bookmarks", "", "", []).text.lower()
`]);
  await page.goto("http://localhost:8176/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "New Telegram video" })).toBeVisible();
  execFileSync(python, ["-c", `
from app import bot, service
from app.db import SessionLocal
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${telegramId})
    assert "Signed out" in bot.dispatch(db, user.id, "logout", "", "", []).text
`]);
  await expect(page.getByRole("heading", { name: "Sign in to Smart Bookmark" })).toBeVisible({ timeout: 10000 });
  await expect(page.getByRole("heading", { name: "New Telegram video" })).toHaveCount(0);
});

test("signs in and manages a real bookmark", async ({ page }, info) => {
  const title = `Browser workflow ${info.project.name} ${"A long bookmark title stays inside its card. ".repeat(7).trim()}`;
  const token = execFileSync(
    process.env.BOOKMARK_TEST_PYTHON!,
    ["-m", "app.demo", "--token-only"],
    { encoding: "utf8" },
  ).trim();
  const start = performance.now();
  await page.goto("/#token=" + token);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("article").first()).toBeVisible();
  console.log(
    info.project.name +
      " navigation to first visible bookmark: " +
      Math.round(performance.now() - start) +
      " ms",
  );
  if (process.env.BOOKMARK_DEMO_SCREENSHOT === "1")
    await page.screenshot({
      path: "../docs/dashboard-" + info.project.name.toLowerCase() + ".png",
    });
  expect(new URL(page.url()).hash).toBe("");
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
  await page.getByRole("button", { name: "Add bookmark", exact: true }).click();
  await expect(page.getByRole("combobox", { name: "Category", exact: true })).toHaveValue("auto");
  await page
    .getByLabel("URL", { exact: true })
    .fill("https://github.com/example/" + info.project.name);
  await page.getByLabel("Title", { exact: true }).fill(title);
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Programming", exact: true })
    .click();
  await page.getByLabel("Tags", { exact: true }).fill("workflow, test");
  await page
    .getByRole("button", { name: "Save bookmark", exact: true })
    .click();
  const search = page.getByRole("searchbox", { name: "Search bookmarks" });
  await search.fill("workflow");
  const item = page
    .getByRole("article")
    .filter({ has: page.getByRole("heading", { name: title }) });
  await expect(item).toBeVisible();
  const heading = item.getByRole("heading", { name: title }).locator("a");
  expect(await heading.evaluate((link) => {
    const lineHeight = parseFloat(getComputedStyle(link).lineHeight);
    return link.clientHeight <= Math.ceil(3 * lineHeight) && link.scrollHeight > link.clientHeight;
  })).toBe(true);
  await item
    .getByRole("button", { name: "Favorite " + title, exact: true })
    .click();
  await expect(
    item.getByRole("button", { name: "Remove favorite " + title }),
  ).toBeVisible();
  await item.getByRole("button", { name: "More options for " + title }).click();
  await item.getByRole("button", { name: "Edit bookmark" }).click();
  await page.getByLabel("Title", { exact: true }).fill("Edited workflow");
  await page
    .getByRole("dialog")
    .getByRole("combobox", { name: "Category", exact: true })
    .selectOption("");
  await page.getByRole("button", { name: "Save changes" }).click();
  if (info.project.name === "Mobile")
    await page.getByRole("button", { name: "Open navigation" }).click();
  await page
    .getByRole("navigation")
    .getByRole("button", { name: "Favorites", exact: true })
    .click();
  await page.getByLabel("Filter by category").selectOption("0");
  await expect(
    page.getByRole("heading", { name: "Favorites", exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Edited workflow" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "list view" }).click();
  await page
    .getByRole("button", { name: "More options for Edited workflow" })
    .click();
  await page
    .getByRole("button", { name: "Delete bookmark", exact: true })
    .click();
  await page
    .getByRole("dialog")
    .getByRole("button", { name: "Delete bookmark" })
    .click();
  await expect(page.getByText("No matching bookmarks")).toBeVisible();
  await page.getByRole("button", { name: "Profile for Demo" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Sign in to Smart Bookmark" }),
  ).toBeVisible();
});
