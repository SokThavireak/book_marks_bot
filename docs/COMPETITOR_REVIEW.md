# Bookmark product comparison

Reviewed December 14, 2026. We tested Recall's public examples and opened Raindrop's registration form. The private-library trials still need a research account email. Findings about Raindrop's organization model, Marklog and MarkIt come from their guides and product examples. Categorization accuracy requires a separate test against human-labeled examples.

| Product | What the workflow offers | What we could use |
| --- | --- | --- |
| Raindrop.io | Each bookmark has one collection and can carry several tags. Users can add tags when saving or later and use a tag to find items across collections. [Collections](https://help.raindrop.io/collections) · [Tags](https://help.raindrop.io/tags) | Give a tutorial one familiar home such as **Information Technology / Coding**, plus tags such as **Python** and **Beginner**. Each tag should lead back to the same bookmark. |
| Recall | Opening the public MIT Python lecture example produced a timestamped transcript and a summary with sections on data types, variables and debugging. At 00:53 the transcript introduces Python basics. The result offered concise and detailed views. This was a preset YouTube example. [Try the lecture](https://www.recall.it/youtube-video-summarizer?v=xAcTmDO6NTI) | Let users inspect the excerpt that led to a topic suggestion. Label whether it came from speech, on-screen text or the post description. |
| Marklog | Its guide describes linking Telegram to an account, sending a URL, then replying to approve suggested tags. [Telegram guide](https://marklog.app/help/bookmarking-with-telegram-and-marklog) | Put the suggested topic and editable tags in the Telegram conversation, with one action to accept and another to correct. |
| MarkIt | Its public examples include food saved from Instagram and TikTok. The company describes searching by what the user remembers about a saved item. [Product examples](https://mark-it.co/) · [Telegram capture](https://mark-it.co/save-from-telegram) | Show recipes from both platforms together under **Cooking**. Offer a platform filter for users who remember where they saw an item. |

## What to test next

On a second public Recall card we saw a YouTube source badge, an AI tag and timestamped transcript links. Clicking **Save** opened a signup dialog. This is a useful distinction for our cards: the source tells people where to watch, the tag helps them find related material, and the transcript lets them check the evidence. [Public Recall card](https://app.recall.it/share/63768245-fb1e-504d-a8bd-9407850510bc)

Use the same public coding tutorial, recipe and ambiguous post in each signed-in product. Record the first suggestion, which evidence the user can see, how many actions it takes to correct the topic and whether both a topic and a second tag retrieve the same bookmark. Repeat with a video lacking a transcript to see if the interface explains the resulting limitation. Start with a single interface language, then run the same retrieval tasks in the languages chosen for launch.
