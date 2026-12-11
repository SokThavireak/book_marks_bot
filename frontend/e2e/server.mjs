import { spawn, execFileSync } from "node:child_process";
const python = process.env.BOOKMARK_TEST_PYTHON;
execFileSync(
  python,
  ["-m", "alembic", "-c", "../backend/alembic.ini", "upgrade", "head"],
  { stdio: "inherit" },
);
const server = spawn(
  python,
  [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    "127.0.0.1",
    "--port",
    "8176",
    "--no-access-log",
  ],
  { stdio: "inherit" },
);
for (const signal of ["SIGINT", "SIGTERM"])
  process.on(signal, () => server.kill());
server.on("exit", (code) => process.exit(code ?? 0));
