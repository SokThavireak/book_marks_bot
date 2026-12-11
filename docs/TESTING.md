# Testing

## Backend

From the project root on Windows, after installing the development requirements:

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\ruff check backend
.\.venv\Scripts\alembic -c backend/alembic.ini check
```

All 33 tests passed on Windows with both Python 3.12.16 and 3.14.7. Coverage includes the ten specified public domains, invalid URLs, concurrent duplicate saves, account isolation, favorites, the seven-day recent filter, category and tag mutations, and search across metadata. The Telegram tests use real SQLite persistence and mocked message delivery, including batch capture, category callbacks and rejected bot credentials. A cross-interface test captures a link through the bot, exchanges its login token, edits the bookmark through the API and reads the edit back through the bot.

The authentication tests cover simultaneous use of one token, expired tokens and sessions, missing CSRF headers, and logout. The schema passed an Alembic upgrade, downgrade and re-upgrade on a temporary SQLite database. The Alembic model drift check and Ruff passed. The live local API returned the same ten sample records after a process restart. Starlette emitted one test-client deprecation warning about its HTTPX transport.

## Dashboard

```powershell
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
$env:PLAYWRIGHT_CHANNEL = "chrome"
npm.cmd --prefix frontend run test:e2e
```

The commands above use installed Google Chrome. To use Playwright's Chromium instead, leave `PLAYWRIGHT_CHANNEL` unset and run `npx.cmd playwright install chromium` from the frontend directory. Browser tests start their own FastAPI process on port 8176 and use a temporary database.

The production build, ESLint and all three Vitest tests passed. Both Playwright workflows passed in 9.1 seconds. They signed in, added a bookmark, selected a suggested category, searched, favorited, edited, filtered, switched to list view, deleted the bookmark and signed out.

## Performance measurements

On Windows using a temporary SQLite file, 30 distinct single-link captures through the Telegram handler took **14.5 ms median** and **19.3 ms p95**. Timing included persistence, classification and the mocked reply. Telegram network delivery adds latency and needs a live-bot measurement.

On localhost, navigation with a fresh token to the first visible bookmark took **265 ms** at 1440 × 900 and **157 ms** at an emulated 390 × 844. Each value is one Chrome observation with ten seeded bookmarks and production assets served by FastAPI.

## External integration coverage

Real Telegram polling and the Telegram in-app browser require a configured bot and device. The Docker Compose configuration targets Python 3.12, while the migration and API tests use native SQLite. Live PostgreSQL and container execution remain unverified.

