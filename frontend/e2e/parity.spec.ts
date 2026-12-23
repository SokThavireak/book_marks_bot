import { test, expect } from "@playwright/test";
import { execFileSync } from "node:child_process";

test("dashboard parity: batch save, remind me, share selected, manage shares, signed-in import, and topics", async ({ page }, info) => {
  const id = info.project.name === "Mobile" ? 941 : 942;
  const username = `parity${id}`;
  const password = "correct horse battery staple";
  execFileSync(process.env.BOOKMARK_TEST_PYTHON!, ["-c", `
from app import auth, service, video_review
from app.db import SessionLocal
with SessionLocal() as db:
    user = service.get_or_create_user(db, ${id})
    assert auth.set_up_password(db, auth.issue_token(db, user.id), ${JSON.stringify(username)}, ${JSON.stringify(password)})
    _, _, rev = video_review.capture_video(db, user.id, "https://www.tiktok.com/@demo/video/987654321", title="Demo Clip")
    video_review.publish_video_review(db, user.id, rev["token"], summary="Short coding clip", category_name="Programming", basis="Caption")
`]);

  await page.goto("/");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page.getByRole("heading", { name: "All bookmarks" })).toBeVisible();

  // F2: Batch Save two links
  await page.getByRole("button", { name: "Batch save" }).click();
  const batchDialog = page.getByRole("dialog");
  await batchDialog.getByRole("textbox").fill(
    "https://example.org/parity-one\nhttps://example.org/parity-two\nhttps://example.org/parity-one",
  );
  await batchDialog.getByRole("button", { name: "Save links" }).click();
  await expect(batchDialog.getByText("2 saved · 0 already in your bookmarks")).toBeVisible();
  await batchDialog.getByRole("button", { name: "Close", exact: true }).click();
  await expect(page.getByText("example.org/parity-one")).toBeVisible();

  // F1: Remind me -> set timezone -> quick In 1 hour -> preview -> confirm -> cancel
  await page.getByRole("button", { name: /Read later for .*Parity One/i }).click();
  const remDialog = page.getByRole("dialog");
  await remDialog.getByRole("button", { name: /Phnom Penh/i }).click();
  await remDialog.getByRole("button", { name: "In 1 hour" }).click();
  await expect(remDialog.getByText("Exact local reminder time")).toBeVisible();
  await remDialog.getByRole("button", { name: "Confirm reminder" }).click();
  await expect(page.getByRole("button", { name: /Reminders \(1\)/ })).toBeVisible();

  // F3: Select 2 bookmarks -> Share selected -> Create share link -> Open ShareView -> Save all -> Revoke
  await page.getByLabel(/Select .*Parity One/i).check();
  await page.getByLabel(/Select .*Parity Two/i).check();
  await page.getByRole("button", { name: "Share selected" }).click();
  const shareDialog = page.getByRole("dialog");
  await expect(shareDialog.getByText(/Anyone with this link/i)).toBeVisible();
  await shareDialog.getByRole("button", { name: "Create share link" }).click();
  const shareUrl = await shareDialog.getByLabel("Generated share link").inputValue();
  expect(shareUrl).toContain("/share#");
  await shareDialog.getByRole("button", { name: "Done" }).click();

  // Open public ShareView while signed in -> Save all works
  await page.goto(shareUrl);
  await expect(page.getByRole("heading", { name: /Shared bookmarks \(2\)/ })).toBeVisible();
  await page.getByRole("button", { name: "Save all" }).click();
  await expect(page.getByText(/0 saved · 2 already in your bookmarks/)).toBeVisible();

  // Back to dashboard -> Manage shared links -> Revoke
  await page.goto("/");
  await page.getByRole("button", { name: "Shared links" }).click();
  const manageDialog = page.getByRole("dialog");
  await expect(manageDialog.getByText("active")).toBeVisible();
  await manageDialog.getByRole("button", { name: "Revoke" }).click();
  await expect(manageDialog.getByText("revoked")).toBeVisible();
  await manageDialog.getByRole("button", { name: "Close", exact: true }).click();

  // Pending /topics queue -> Accept proposed folder
  await page.getByRole("button", { name: /Pending topics \(1\)/ }).click();
  const topicsDialog = page.getByRole("dialog");
  await topicsDialog.getByRole("button", { name: "Accept Programming" }).click();
  await expect(topicsDialog.getByText("No pending video topic reviews right now.")).toBeVisible();
  await topicsDialog.getByRole("button", { name: "Close", exact: true }).click();
});
