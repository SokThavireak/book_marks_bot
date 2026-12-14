# Bookmark product comparison

Reviewed December 14, 2026. We completed live signed-in trials in **Raindrop.io** (`app.raindrop.io`) and **Recall** (`app.recall.it`) using the same 4 representative links from Step 1, alongside earlier guide reviews of Marklog and MarkIt.

## Links tested in both live trials

1. **Facebook Reel (AI/MCP):** `https://www.facebook.com/reel/1854912548967551`
2. **TikTok Creator (AI):** `https://www.tiktok.com/@maverickgpt?is_from_webapp=1&sender_device=pc`
3. **YouTube Tutorial (Python):** `https://www.youtube.com/watch?v=kqtD5dpn9C8`
4. **Web Docs (React):** `https://react.dev/learn`

## Live trial results: Raindrop.io vs. Recall

| Criterion | Raindrop.io (live trial) | Recall (`app.recall.it`, live trial) |
| --- | --- | --- |
| **Saving a video** | Fast 2-click flow (`Add` → paste URL → `Submit`). Asynchronously enriched all 4 links within 2–3 seconds, including TikTok (`Maverick Maltin \| AI & ChatGPT on TikTok`) and Facebook Reel full caption. Auto-grouped FB, TikTok, and YouTube under the **Videos** filter. | Fast paste-and-create flow (`Add a URL`). Embedded YouTube player cleanly and recognized TikTok as a structured profile card (avatar, handle, bio). **Partially failed on Facebook Reel:** saved author + caption + thumbnail, but warned *"couldn't retrieve the post's video transcript."* |
| **Understanding content** | No automatic summary or transcript shown by default. Displays title, short meta description, optional Markdown note, and an AI `Ask` button. | **Strong on YouTube & web docs:** generated a timestamped section-by-section `Concise summary` (`Play at MM:SS`) and indexed the full transcript/article. **Limited on Facebook Reel & TikTok profile:** caption/bio only, no auto-summary. |
| **Organizing under multiple topics** | **1 Collection + unlimited manual tags.** Adding `Python` and `Beginner` to the YouTube tutorial immediately showed `#Python` and `#Beginner` on the card and updated the sidebar `Tags (2)` filter. No automatic topic/tag suggestion. | **AI auto-tags + manual tags.** Auto-tagged 3 of 4 items (`Python Programming`, `React`, `AI & ChatGPT`; Facebook Reel had no auto-tag). Adding `Beginner` manually worked immediately alongside `Python Programming`, plus entity links and Knowledge Graph. |
| **Finding it again** | Searching `Python` returned `1 bookmarks found` with `Python` highlighted in the title and description excerpt; sidebar tags filter cleanly across collections. | Live search for `Python` returned `1 card`, surfaced `Related Tags: PythonProgramming` and `Ask Chat about “Python”`, and showed **content match counts** (`50 READER` transcript matches, `5 NOTES` summary matches) with a highlighted transcript snippet. |

## Other references (from product guides)

| Product | What the workflow offers | What we could use |
| --- | --- | --- |
| Marklog | Linking Telegram to an account, sending a URL, then replying to approve suggested tags. [Telegram guide](https://marklog.app/help/bookmarking-with-telegram-and-marklog) | Put the suggested topic and editable tags right in the Telegram reply, with one action to accept and another to correct. |
| MarkIt | Groups food saved from Instagram and TikTok together and searches by what the user remembers. [Product examples](https://mark-it.co/) · [Telegram capture](https://mark-it.co/save-from-telegram) | Keep **topic folders** primary and **platforms** (`YouTube`, `Facebook`, `TikTok`, `Instagram`) as secondary filters. |

## Features we should adopt and why

1. **YouTube transcript & timestamped summaries (from Recall):** Recall turned the 1-hour Python tutorial into scannable sections with `Play at MM:SS` links and `50` searchable transcript matches, whereas our app currently only reads YouTube's oEmbed title. Adding YouTube transcript extraction will improve both folder accuracy and search.
2. **Auto-suggested tags alongside 1 primary folder (combining Raindrop.io + Recall):** Raindrop's 1-collection + multi-tag model matches our schema, while Recall proved how helpful automatic tags (`Python Programming`, `React`, `AI & ChatGPT`) are on capture. Auto-suggesting 2–3 tags (while letting users add tags like `Beginner`) solves the multi-topic problem without duplicating folders.
3. **Clear limitation notices when video content can't be read (from Recall):** Even Recall couldn't fetch the Facebook Reel transcript and told the user clearly (*"couldn't retrieve the post's video transcript"*). Our local social-video OCR/audio reader is actually an advantage on Facebook/TikTok when public media is available—and when it isn't, we should keep showing clearly what evidence (`Video content` vs. `Page text`) drove the suggestion.
4. **In-content search match snippets (from Recall):** Showing *why* a bookmark matched a search query (e.g., matching a snippet from the summary/notes/transcript, not just the title) makes finding saved videos much faster.
