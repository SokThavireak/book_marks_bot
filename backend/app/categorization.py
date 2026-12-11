import re
from urllib.parse import unquote, urlsplit

from .page_metadata import EMPTY_PAGE

GENERIC_KEYWORDS = {"video", "social"}

# Each rule declares a system category, its visual identity, hosts and keywords.
RULES = [
    (
        "Artificial Intelligence",
        "brain",
        "#7C3AED",
        "openai.com anthropic.com huggingface.co",
        "ai llm gpt openai neural machine-learning",
    ),
    ("Technology", "cpu", "#2563EB", "theverge.com arstechnica.com", "technology hardware gadgets"),
    (
        "Programming",
        "code",
        "#059669",
        "github.com gitlab.com stackoverflow.com python.org",
        "coding programming python javascript typescript software",
    ),
    ("Business", "briefcase", "#A16207", "hbr.org entrepreneur.com", "business startup strategy"),
    (
        "Education",
        "graduation-cap",
        "#0369A1",
        "coursera.org edx.org khanacademy.org",
        "course education lecture tutorial",
    ),
    ("Design", "palette", "#DB2777", "figma.com dribbble.com behance.net", "design typography figma ux"),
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
        "notion.so notion.com trello.com todoist.com",
        "productivity workflow planner",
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
    url_text = unquote(f"{domain} {parts.path} {parts.query}")
    # Other links in a batch must not influence this bookmark.
    context = re.sub(r"https?://\S+", "", context, flags=re.IGNORECASE)
    signals = [(url_text, 3), (context, 1), (page.title, 4), (page.description, 2), (page.headings, 2)]
    sources = [(f" {' '.join(words(value))} ", weight) for value, weight in signals if value]
    scores = []
    rules = [(name, hosts.split(), keys.split()) for name, _, _, hosts, keys in RULES]
    rules.extend((name, (), [name]) for name in custom_names)
    for name, hosts, keywords in rules:
        score = 10 * any(domain == host or domain.endswith("." + host) for host in hosts)
        for key in keywords:
            tokens = words(key)
            if tokens:
                phrase = f" {' '.join(tokens)} "
                evidence = sum(weight for source, weight in sources if phrase in source)
                score += min(evidence, 3) if key.casefold() in GENERIC_KEYWORDS else evidence
        if score:
            scores.append((name, score))
    return sorted(scores, key=lambda item: -item[1])
