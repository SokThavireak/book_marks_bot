# Product decisions

- A capture saves every valid link. Clear matches are filed automatically and uncertain links stay uncategorized until the user chooses a category.
- Telegram captures of Facebook videos, TikTok clips and Instagram Reels require explicit topic approval. Coding lessons can share the category **Information Technology / Coding** across all three platforms. Skipping preserves the original bookmark.
- TikTok and Instagram source folders appear independently at five distinct clips per owner and include clips regardless of their approved topic. Profile links and repeat links with tracking parameters do not count toward the threshold. Other sites use six distinct eligible links for automatic filing.
- A private Telegram setup link connects a username and password to the account's bookmark library. The API scopes bookmark, category and tag access to the signed-in owner.
- Up to twenty links fit in one capture. Users can open individual category pickers after saving a batch.
- Category rules use public page previews when available. The worker requests previews directly from the destination and falls back to URL clues when a page cannot be read.
- The dashboard supports both a compact list and a card grid. Search spans bookmark metadata, category and tags.
- Recently added shows links saved within the past seven days. Its category and search filters can narrow that period further.
- Demo data is created only through an explicit local CLI command and belongs to a dedicated account.

## Limits and next steps

The MVP handles private chats and HTTP(S) links. Its search uses database substring matching and its category vocabulary comes from deterministic rules. Measure realistic library sizes before adding a full-text index. Check real mobile Telegram login and capture latency with a dedicated bot. Before a public release, exercise PostgreSQL migrations, backup and restore, HTTPS proxy settings and the polling worker under expected traffic.

