import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const directory = mkdtempSync(join(tmpdir(), "smart-bookmark-e2e-"));
const cli = fileURLToPath(import.meta.resolve("@playwright/test/cli"));
try {
  const result = spawnSync(
    process.execPath,
    [cli, "test", ...process.argv.slice(2)],
    {
      stdio: "inherit",
      env: { ...process.env, BOOKMARK_TEST_DIR: directory },
    },
  );
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 1;
} finally {
  rmSync(directory, {
    recursive: true,
    force: true,
    maxRetries: 5,
    retryDelay: 200,
  });
}
