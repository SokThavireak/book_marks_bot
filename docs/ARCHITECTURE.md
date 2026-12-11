# Architecture

The Telegram polling process and the FastAPI process each open SQLAlchemy sessions against the same database. Both call the services in `backend/app/service.py`. The service scopes reads and writes by the authenticated owner. The database enforces uniqueness on the owner and normalized URL. Categories are shared defaults or private to one owner. Tags are private. Deleting a category leaves its bookmarks uncategorized.

The Telegram worker validates URLs and fetches a bounded HTML preview directly from the public destination. It checks resolved addresses and each redirect before connecting. Titles and descriptions can populate the bookmark. The classifier scores URL clues, page titles, descriptions and headings, plus the message context for a single link. It automatically assigns strong matches and offers suggestions when scores are close or weak. The dashboard suggestions endpoint uses URL clues.

The bot issues a five-minute setup link containing a random 256-bit token in the URL fragment. Creating credentials consumes that token, binds the username to the Telegram user's existing library and creates a session in one transaction. Passwords use salted scrypt hashes. Subsequent sign-ins use the username and password and issue an HttpOnly SameSite session cookie. The database stores SHA-256 hashes of random setup and session tokens. Each authenticated mutation requires a session-derived CSRF header. Signing out of a Telegram account revokes its dashboard sessions and locks its bot access in the same transaction. Sessions expire after fourteen days.

The React app uses same-origin requests. Vite proxies API traffic during development. The built bundle is served directly by FastAPI. Use the documented server command to disable access logs because search and suggestion requests can include private text in their query strings. Configure any reverse proxy to omit these query strings too.

The web app and worker use PostgreSQL. The worker leaves synchronous database work to a thread. In-process request budgets suit a single API worker. For multiple replicas, share rate-limit state and keep exactly one Telegram poller.

