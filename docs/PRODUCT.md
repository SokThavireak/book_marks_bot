# Product decisions

- A capture saves every valid link. Clear matches are filed automatically and uncertain links stay uncategorized until the user chooses a category.
- Telegram captures of Facebook videos, TikTok clips and Instagram Reels require explicit topic approval. Coding lessons can share the category **Information Technology / Coding** across all three platforms. Skipping preserves the original bookmark.
- TikTok and Instagram source folders appear independently at five distinct clips per owner and include clips regardless of their approved topic. Profile links and repeat links with tracking parameters do not count toward the threshold. Other sites get a source folder after six distinct eligible links, and the bookmark keeps its primary topic.
- A private Telegram setup link connects a username and password to the account's bookmark library. The API scopes bookmark, category and tag access to the signed-in owner.
- Up to twenty links fit in one capture. Users can open individual category pickers after saving a batch.
- Category rules use public page previews when available. The worker requests previews directly from the destination and falls back to URL clues when a page cannot be read.
- The dashboard puts topics first. A bookmark has one primary folder and can have several independent tags. The platform filter answers where a link came from. Tags answer other questions such as which projects use it, the programming language, or the intended audience. Neither operation requires duplicating the bookmark.
- Recently added shows links saved within the past seven days. Its category and search filters can narrow that period further.
- Demo data is created only through an explicit local CLI command and belongs to a dedicated account.

## Limits and next steps

Before expanding classification rules, collect a small set of links the user considers misfiled, record the expected topic, and distinguish wrong automatic assignments from cases where the bot appropriately asks for help. Track both automatic-filing accuracy and how often the bot can confidently file a link.

### Multilingual support after the core workflow stabilizes

Confirm the first target market and language with users. Translate the capture, review, search and editing flows in both Telegram and the dashboard. Keep user-created folder names and tags in the user's own language. Treat interface translation, classification vocabulary, and speech/OCR support as separate deliverables. Test equivalent bookmarks in each supported language before claiming the same categorization quality.

The MVP handles private chats and HTTP(S) links. Its search uses database substring matching and its category vocabulary comes from deterministic rules. Measure realistic library sizes before adding a full-text index. Check real mobile Telegram login and capture latency with a dedicated bot. Before a public release, exercise PostgreSQL migrations, backup and restore, HTTPS proxy settings and the polling worker under expected traffic.

