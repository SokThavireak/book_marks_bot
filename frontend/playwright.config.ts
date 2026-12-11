import { defineConfig } from "@playwright/test";
import { existsSync } from "node:fs";
import { resolve, join } from "node:path";
const work = process.env.BOOKMARK_TEST_DIR;
if (!work) throw new Error("Start browser tests with npm run test:e2e");
process.env.BOOKMARK_TEST_SQLITE_URL =
  "sqlite:///" + join(work, "library.db").replaceAll("\\", "/");
process.env.PYTHONPATH = resolve("../backend");
process.env.COOKIE_SECURE = "false";
const localPython = resolve(
  process.platform === "win32"
    ? "../.venv/Scripts/python.exe"
    : "../.venv/bin/python",
);
process.env.BOOKMARK_TEST_PYTHON =
  process.env.BOOKMARK_TEST_PYTHON ??
  (existsSync(localPython) ? localPython : "python");
const channel = process.env.PLAYWRIGHT_CHANNEL || undefined;
export default defineConfig({
  testDir: "e2e",
  workers: 1,
  use: { baseURL: "http://127.0.0.1:8176", channel },
  webServer: {
    command: "node e2e/server.mjs",
    url: "http://127.0.0.1:8176/health",
    reuseExistingServer: false,
  },
  projects: [
    { name: "Desktop", use: { viewport: { width: 1440, height: 900 } } },
    {
      name: "Mobile",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
});
