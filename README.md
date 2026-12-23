# Smart Telegram Bookmark Manager

Send a link in a private Telegram chat, then use the dashboard to find it again. The bot reads public page previews and automatically files clear matches into existing categories. The web app and the worker share one database.

View the seeded demo on [desktop](docs/dashboard-desktop.png) and [mobile](docs/dashboard-mobile.png).

### Create a subfolder in Telegram

Tap **Create subfolder** on a bookmark or in `/categories`. Open a folder to see its immediate children. Tap another folder to go deeper or **Back** to go up one level. When the path is right, tap **Confirm new subfolder here** and reply with just the name, such as `AI Tools`. Reply `/back` to the prompt to return without creating anything. Starting from a bookmark also files it in the new folder. Starting from `/categories` creates an empty folder.

To move a bookmark into an existing folder, tap **Choose folder**, open the destination and tap **Confirm save here**.

### Automatic subfolders in Telegram

Tap **Reanalyze** on a bookmark filed in a top-level topic folder. The bot creates or reuses one child folder and moves that bookmark there automatically. For example, a Nano Banana tutorial under Programming can go into **Programming / Image Generation**. Use **Choose folder** to move it back. Bookmarks already in subfolders, source folders or without a topic stay where they are.

For AI naming, set `SUBFOLDER_MODEL` in the worker environment to an installed local Ollama model and restart the worker. The bot uses `VIDEO_TRANSLATION_MODEL` if no separate model is set. It sends the parent, child names, tags and up to 4,000 characters of bookmark content to Ollama on 127.0.0.1 port 11434. If the model is unavailable, the bot uses built-in topic rules. If no topic is identified, it keeps the current folder.

## Run locally on Windows

Run these commands in PowerShell from the project root. Install Python 3.12 or later, Node.js 22 and Git first. Set `DATABASE_URL` in the root `.env` to the PostgreSQL connection URL shared by the web app and bot.

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
py -3 -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements-dev.txt
.\.venv\Scripts\alembic -c backend/alembic.ini upgrade head
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000 --reload --reload-dir backend --no-access-log
```

FastAPI serves the built dashboard at **http://localhost:8000/** and its health check at **http://localhost:8000/health**. Uvicorn reloads the API when Python files under `backend` change.

For live frontend updates, run `npm.cmd --prefix frontend run dev` in a second terminal and open **http://localhost:5173/**. Vite updates the open dashboard when you save frontend files and forwards API requests to port 8000. To have Telegram open this development dashboard, set `DASHBOARD_URL=http://localhost:5173` and restart the bot worker. Restart the Python processes after changing `.env`.

### Try the dashboard without Telegram

In a second terminal at the project root, generate a login link for a dedicated local demo account. This seeds ten sample bookmarks and prints a private link that expires in five minutes. Open the link and select **Sign in**. Run the command again for a fresh link.

To see your Telegram bookmarks, sign in with your username and password. The dashboard refreshes your bookmarks while the tab is visible.

```powershell
$env:PYTHONPATH = "backend"
$env:DASHBOARD_URL = "http://localhost:8000"
.\.venv\Scripts\python -m app.demo
```

### Connect Telegram

Create a bot with Telegram's **@BotFather** and set `TELEGRAM_BOT_TOKEN` in your local `.env`. Set `DASHBOARD_URL` to the dashboard address reachable from the device opening the link. A localhost address works when you open it on the computer running the server. A phone needs a reachable address. Use HTTPS and `COOKIE_SECURE=true` for a hosted instance.

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python -m app.bot
```

Choose **Sign up** on the dashboard or send `/create_account` to the bot in Telegram. Tap **Create account** in the bot's reply within five minutes, then choose a username and password. This connects your credentials to the library owned by your Telegram account. After setup, sign in at `/login` with your credentials. When sign-in succeeds, the bot unlocks and updates its sign-in message with the bookmark menu. To show an **Open Telegram bot** link during sign-up, set `VITE_TELEGRAM_BOT_USERNAME` to your public bot username in `frontend/.env.local` and rebuild the frontend. Omit the leading `@`.

Tap **Sign out** in the bot menu, send `/logout`, or use **Sign out** in the dashboard profile. Either action signs the same account out of Telegram and all its dashboard sessions. Signing in with your username and password restores access in both places.

Paste or forward links to save them. Tap **Choose folder** to file a link in an existing folder, or tap **Create folder** and reply with a name to save the link there. If the bot is unsure, it saves the link uncategorized. Private pages, pages that require JavaScript, and some social share links may only provide URL clues. Other commands include `/help`, `/bookmarks`, `/categories`, `/search keyword` and `/stats`. Run one polling worker per bot token.

**Browse by topic.** In the dashboard, open a topic such as **IT / Coding** to find bookmarks across sites. Narrow your results by platform or tag. A bookmark can have one primary topic and several tags, such as `Python`, `beginner` and `workshop`. In Telegram, **Categories** (`/categories`) lets you browse by source or choose **All topics**. Tap **New folder**, or send `/newfolder IT / Coding`, to create a topic you can use across sources.

**Video topic review.** Send a Facebook video, TikTok clip or Instagram Reel in a private bot chat. The bot saves the link first, analyzes accessible media, and sends a proposed folder. A programming lesson can suggest **Information Technology / Coding**. Choose **Accept folder**, **Change folder**, or **Skip topic filing**. Accepting saves the topic and available summary to the bookmark. If the platform blocks playback, the bot labels suggestions based on page or caption text. You can send a video file up to 20 MiB with the original link in its Telegram caption to retry with the footage.

Accepting or skipping a topic shows the next ready video review. Send `/topics` to reopen the next pending review from your private library.

Your fifth distinct TikTok video creates your **TikTok** source folder. The same rule applies separately to Instagram Reels. Source folders include reviewed and pending clips, while accepted topics remain searchable across platforms. Other sites get a source folder after six distinct eligible links. A bookmark keeps its primary topic when it joins a source folder. See [local video analysis and model setup](docs/VIDEO_ANALYSIS.md) for supported formats, evidence types and limits.

Leave a bookmark's title blank to use the public video or webpage title. The bot can use a Telegram caption for a single video when its public title is unavailable. If the page has a generic title, the app can build a readable name from its address, such as **YouTube Login**.

Hover over a video preview in the dashboard or select **Play preview**. Supported YouTube, public TikTok, Facebook Reel and direct video previews play muted. The five seconds are measured from the video itself, so time spent loading doesn’t cut the preview short. If a preview is unavailable, use the bookmark title to open the original video.

For regular websites, hover over or select **Preview page** on the card to see the page's public image, title and summary when available. Select **Open website** to visit the full page.

With a hosted HTTPS dashboard, **Open dashboard** buttons launch the dashboard inside Telegram as a Mini App. The **Menu** button beside Telegram's message field lists commands. Set `TELEGRAM_MINI_APP_URL` to the dashboard's HTTPS origin if you also want that menu to show **Open**. Set `COOKIE_SECURE=true` for the API. The worker registers the menu with Telegram on startup.

### Docker Compose

With Docker Compose installed, set `DATABASE_URL` in the root `.env` to your PostgreSQL connection URL, then run from the repository root. The Docker image builds React from `frontend/` and serves it alongside FastAPI from `backend/`. The web service binds to the local computer. A migration job prepares PostgreSQL before the web app and bot start.

```powershell
docker compose up --build -d web
docker compose exec web python -m app.demo
```

To include the configured Telegram worker, run `docker compose --profile telegram up --build -d`. Use `docker compose --profile telegram down` to stop the services. PostgreSQL keeps the data between starts. For a custom dashboard origin in Compose, set `COMPOSE_DASHBOARD_URL`.

### Deploy Docker to Vercel

The root `vercel.json` builds the dashboard and FastAPI together from `Dockerfile`. Telegram posts messages and button taps to the authenticated FastAPI route at `/telegram/webhook`. No polling worker is needed on Vercel or your PC. The dashboard and bot share PostgreSQL. [Vercel Docker Compose deployment guide](https://vercel.com/i/can-you-run-docker-compose-on-vercel).

1. From this directory, run `npx.cmd vercel@latest login` and `npx.cmd vercel@latest link` in PowerShell. Select the Vercel project that should host Smart Bookmark.
2. Create a PostgreSQL database reachable from Vercel, preferably in the same region. In the Vercel project settings, set these production environment variables.

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | The provider's PostgreSQL URL. The app accepts `postgresql://`, `postgres://`, and `postgresql+psycopg://`. Keep the provider's TLS options, such as `?sslmode=require`. |
   | `PORT` | `8000` |
   | `COOKIE_SECURE` | `true` |
   | `DASHBOARD_URL` | Your production HTTPS dashboard origin, such as `https://your-project.vercel.app`. |
   | `TELEGRAM_BOT_TOKEN` | Your Telegram token, entered as a sensitive production variable. |
   | `TELEGRAM_MINI_APP_URL` | Optional. Use the same HTTPS origin to enable the bot's **Open** menu. |

3. Apply the schema to the hosted database before deploying. Enter the direct PostgreSQL connection URL when prompted. This initializes the schema and leaves any existing local SQLite records in the local file.

   ```powershell
   $database = Read-Host 'Direct PostgreSQL URL' -AsSecureString
   $env:DATABASE_URL = [pscredential]::new('postgres', $database).GetNetworkCredential().Password
   try {
       .\.venv\Scripts\python -m alembic -c backend/alembic.ini upgrade head
   } finally {
       Remove-Item Env:DATABASE_URL
   }
   ```

4. Stop any local polling worker using the same Telegram token, then run `npx.cmd vercel@latest deploy --prod`. Open `/health` on the production origin and check for `{"status":"ok"}`. Register one trusted production origin with Telegram after deployment. Run the commands below with the matching bot token in the root `.env`. Repeat only if the token or origin changes. Starting a polling worker with this token removes the webhook.

   ```powershell
   $env:PYTHONPATH = "backend"
   .\.venv\Scripts\python -m app.register_webhook https://bookmarksbot-alpha.vercel.app
   ```

   Registration checks that unsigned requests fail and signed requests succeed. It preserves queued updates. Send `/help` in Telegram to check delivery.

## Configuration

| Variable | Local default | Purpose |
| --- | --- | --- |
| TELEGRAM_BOT_TOKEN | empty | Required for Telegram polling |
| DASHBOARD_URL | http://localhost:8000 | Base URL sent by the local bot and demo command |
| TELEGRAM_MINI_APP_URL | empty | HTTPS dashboard URL for Telegram's **Open** menu |
| DATABASE_URL | Required | PostgreSQL connection shared by the API, bot and migrations |
| COOKIE_SECURE | false | Set true for HTTPS |
| COMPOSE_DASHBOARD_URL | http://localhost:8000 | Dashboard origin inside the Compose configuration |

For PostgreSQL, point the native processes and migrations at the same database. The initial migration seeds all twelve system categories.

## Verification and design

See [testing and measurements](docs/TESTING.md), [architecture](docs/ARCHITECTURE.md), [product decisions](docs/PRODUCT.md) and the [implementation checklist](docs/CHECKLIST.md). Interactive API documentation is available locally at `/docs`.

# book_marks_bot
# book_marks_bot

## Reminders, Migrations & Worker Startup

1. **Apply database migrations** (includes `0011_reminders_and_batch_updates` and `0012_share_links` for `users.timezone`, `reminders`, `processed_updates`, `share_drafts`, and `share_links`):
   ```bash
   PYTHONPATH=backend .venv/Scripts/alembic -c backend/alembic.ini upgrade head
   ```
2. **Polling mode** (dispatches due reminders automatically inside `watch_login_prompts`):
   ```bash
   PYTHONPATH=backend .venv/Scripts/python -m app.bot
   ```
3. **Webhook mode — standalone periodic reminder worker** (run alongside the hosted FastAPI webhook container, or invoke with `--once` from a scheduler/cron):
   ```bash
   PYTHONPATH=backend .venv/Scripts/python -m app.reminder_worker
   # Or run a single sweep and exit:
   PYTHONPATH=backend .venv/Scripts/python -m app.reminder_worker --once
   ```
4. **Custom reminder offsets, absolute date & time picker, and dashboard notifications**:
   - In Telegram, **Remind me** offers **In 1 hour**, **Tomorrow morning**, custom countdown **Year / Month / Day / Hr / Min** units (cumulative across units, with per-unit **Edit / Cancel / Back**, end-of-month calendar clamping, timezone onboarding, and explicit confirmation), and **Select date & time** (step-by-step inline calendar picker for year, month, valid day, AM/PM hour, and any minute 00–59 with DST validation and explicit local confirmation).
   - On the dashboard, the toolbar bell polls owner-only due reminders (`GET /api/v1/notifications/reminders`, including scheduled, sent, and failed due deliveries) automatically and on tab return. Dismiss/read state is stored per account in browser `localStorage` (`reminders_read_u<user_id>`) keyed by reminder ID and due timestamp so dismissing never cancels queued Telegram delivery.
5. **Shareable bookmark links (F3 extension) & Dashboard parity**:
   - From `/bookmarks` → **Share selected** → **Preview** in Telegram, or using card checkboxes + **Share selected** on the dashboard, users can create a 14-day share link (explicit anyone-with-link warning, notes off by default, preview revalidation, and owner **Revoke** via Telegram or **Shared links** on the dashboard).
   - Share links use a URL fragment (`/share#<opaque_token>`) so tokens stay out of server access logs, look up frozen snapshots via public `POST /api/v1/shares/lookup` (`Cache-Control: no-store`, no owner info, no later private edits), and expire automatically after 14 days unless revoked earlier. Signed-in recipients on `/share#<token>` can **Save** individual items or **Save all** directly (duplicate-safe, no overwrite) alongside **Copy**, **Back**, and **Save via bot**.
   - Pasting a share URL alone in private bot chat or opening `/start share_<token>` via **Save via bot** shows the shared links with **Copy**, duplicate-safe **Save** / **Save all** (no overwrite), **Back**, and pagination, without ever auto-saving the `/share#...` wrapper URL.
   - The dashboard toolbar also exposes **Batch save** (multiline URLs/text with distinct saved/existing/failed counts and share-link recognition), **Reminders** (per-bookmark **Remind me** with timezone setup, quick/countdown/calendar modes, preview + confirm, reschedule/cancel synced with the bot worker & bell), **Pending topics** (manual accept, folder choice, or skip for pending video reviews), and **Help**.

## Email Signup, Continue with Google & Account Linking (A1–A3)

1. **Migration order:** Apply migrations in order up to `0013_email_google_auth` (`0011_reminders_and_batch_updates` → `0012_share_links` → `0013_email_google_auth`) **before** enabling the provider flags:
   ```bash
   PYTHONPATH=backend .venv/Scripts/alembic -c backend/alembic.ini upgrade head
   ```
   Existing Telegram accounts, passwords, sessions, bookmarks, reminders, and share links remain intact and working while both flags are off.
2. **Default-off provider flags & required Vercel environment variables:**
   - `EMAIL_AUTH_ENABLED` — default `false`. Set `true` only after `0013_email_google_auth` is applied and verified sender credentials are set.
   - `EMAIL_FROM` — verified sender address (e.g. `Smart Bookmark <no-reply@your-verified-domain.com>`).
   - `RESEND_API_KEY` — server-side Resend API key for verified-domain email delivery (or `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_USE_TLS=true` for SMTP). Never expose provider keys to the frontend.
   - `AUTH_CODE_SECRET` — high-entropy server-side secret used to HMAC-key 6-digit verification code digests.
   - `GOOGLE_AUTH_ENABLED` — default `false`. Set `true` only after `0013_email_google_auth` is applied and `GOOGLE_CLIENT_ID` is configured.
   - `GOOGLE_CLIENT_ID` — Google OAuth 2.0 Web Client ID for Google Identity Services ID-token verification (`aud`).
3. **Google Cloud Console setup:**
   - Add `https://bookmarksbot-alpha.vercel.app` (and `http://localhost:8000` / `http://localhost:5173` for local dev) under **Authorized JavaScript origins** for the OAuth Web Client ID. No Gmail API scopes are requested or required.
4. **Account linking (Settings → Sign-in methods):**
   - Existing Telegram users can add a verified email + password or connect Google while preserving their internal user ID and all saved data.
   - Dashboard-first email/Google users can connect Telegram via a 10-minute single-use link confirmed in the bot; if the Telegram account already belongs to another account, both accounts are preserved with no data overwritten.
