import re
from urllib.parse import parse_qsl, unquote, urlsplit

from .page_metadata import EMPTY_PAGE

GENERIC_KEYWORDS = {"video", "social"}
AGGREGATORS = {"youtube.com", "youtu.be", "instagram.com", "x.com", "twitter.com", "reddit.com"}
COMPOUND_KEYWORDS = {
    "agent",
    "agents",
    "aiagent",
    "aiagents",
    "aiengineer",
    "aitools",
    "chatgpt",
    "claude",
    "coding",
    "course",
    "design",
    "docker",
    "figma",
    "gemini",
    "gpt",
    "obsidian",
    "python",
    "react",
    "tutorial",
    "webdev",
}

# Each rule declares a system category, its visual identity, hosts and keywords.
RULES = [
    (
        "Artificial Intelligence",
        "brain",
        "#7C3AED",
        "openai.com anthropic.com huggingface.co claude.ai perplexity.ai",
        "ai llm gpt chatgpt claude gemini copilot mcp rag agent agents aiagent aiagents aiengineer aitools openai anthropic neural machine-learning deep-learning",
    ),
    ("Technology", "cpu", "#2563EB", "theverge.com arstechnica.com", "technology hardware gadgets"),
    (
        "Programming",
        "code",
        "#059669",
        "github.com gitlab.com stackoverflow.com python.org react.dev",
        "coding programming python javascript typescript react reactjs nextjs jsx software html css tailwind nodejs docker api frontend backend webdev sql debugging source-code code-editor web-development",
    ),
    ("Business", "briefcase", "#A16207", "hbr.org entrepreneur.com", "business startup strategy"),
    (
        "Education",
        "graduation-cap",
        "#0369A1",
        "coursera.org edx.org khanacademy.org",
        "course education lecture tutorial",
    ),
    (
        "Design",
        "palette",
        "#DB2777",
        "figma.com dribbble.com behance.net canva.com framer.com",
        "design typography figma ux ui wireframe prototype",
    ),
    ("News", "newspaper", "#B91C1C", "reuters.com apnews.com bbc.com", "news politics headline"),
    (
        "Finance",
        "wallet",
        "#047857",
        "investopedia.com finance.yahoo.com",
        "finance investing stocks budget",
    ),
    (
        "Entertainment",
        "play",
        "#C2410C",
        "youtube.com youtu.be netflix.com",
        "movie music video entertainment",
    ),
    (
        "Social Media",
        "users",
        "#4F46E5",
        "instagram.com x.com twitter.com reddit.com",
        "social influencer",
    ),
    (
        "Productivity",
        "check-square",
        "#0F766E",
        "notion.so notion.com trello.com todoist.com raindrop.io",
        "productivity workflow planner bookmark bookmarks obsidian notes",
    ),
    ("Shopping", "shopping-bag", "#9333EA", "amazon.com ebay.com etsy.com", "shopping deal coupon"),
]


def classify(url: str, context: str = "") -> list[str]:
    return [name for name, _ in rank_categories(url, context)[:3]]


def words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def rank_categories(url, context="", page=EMPTY_PAGE, custom_names=()):
    parts = urlsplit(url)
    domain = parts.hostname or ""
    search_terms = " ".join(
        value for key, value in parse_qsl(parts.query) if key in {"q", "query", "search", "title"}
    )
    url_text = f"{unquote(parts.path)} {search_terms}"
    # Other links in a batch must not influence this bookmark.
    context = re.sub(r"https?://\S+", "", context, flags=re.IGNORECASE)
    signals = [(url_text, 3), (context, 3), (page.title, 4), (page.description, 2), (page.headings, 2)]
    sources = [(f" {' '.join(words(value))} ", weight) for value, weight in signals if value]
    scores = []
    rules = [(name, hosts.split(), keys.split()) for name, _, _, hosts, keys in RULES]
    rules.extend((name, (), [name]) for name in custom_names)
    for name, hosts, keywords in rules:
        matched_host = next(
            (host for host in hosts if domain == host or domain.endswith("." + host)), None
        )
        # A dedicated site's homepage is informative. An individual article or clip
        # on that site can cover a completely different topic.
        score = 0
        if matched_host:
            homepage = not parts.path.strip("/") and not parts.query
            score = 10 if homepage and matched_host not in AGGREGATORS else 2
        for key in keywords:
            tokens = words(key)
            if tokens:
                phrase = f" {' '.join(tokens)} "
                if len(tokens) == 1 and tokens[0] in COMPOUND_KEYWORDS:
                    token = tokens[0]
                    evidence = sum(
                        weight
                        for source, weight in sources
                        if phrase in source or any(token in word for word in source.split())
                    )
                else:
                    evidence = sum(weight for source, weight in sources if phrase in source)
                score += min(evidence, 1) if key.casefold() in GENERIC_KEYWORDS else evidence
        if score:
            scores.append((name, score))
    return sorted(scores, key=lambda item: -item[1])
