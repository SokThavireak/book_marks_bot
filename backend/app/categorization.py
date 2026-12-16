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
        "ai llm gpt chatgpt claude gemini copilot mcp rag prompt prompts prompting nano-banana midjourney agent agents aiagent aiagents aiengineer aitools openai anthropic neural machine-learning deep-learning បញ្ញាសិប្បនិម្មិត 人工智能 大模型 机器学习 深度学习 智能体 提示词 提示詞",
    ),
    (
        "Technology",
        "cpu",
        "#2563EB",
        "theverge.com arstechnica.com",
        "technology hardware gadgets បច្ចេកវិទ្យា 科技 硬件 数码",
    ),
    (
        "Programming",
        "code",
        "#059669",
        "github.com gitlab.com stackoverflow.com python.org react.dev",
        "coding programming python javascript typescript react reactjs nextjs jsx software html css tailwind nodejs docker api frontend backend webdev sql debugging source-code code-editor web-development សរសេរកូដ កម្មវិធី 编程 代码 开发 前端 后端 程序员 算法 数据库",
    ),
    (
        "Business",
        "briefcase",
        "#A16207",
        "hbr.org entrepreneur.com",
        "business startup strategy អាជីវកម្ម ធុរកិច្ច 商业 创业 战略 营销",
    ),
    (
        "Education",
        "graduation-cap",
        "#0369A1",
        "coursera.org edx.org khanacademy.org",
        "course education lecture tutorial អប់រំ មេរៀន វគ្គសិក្សា 教育 课程 教程 入门 学习 讲座",
    ),
    (
        "Design",
        "palette",
        "#DB2777",
        "figma.com dribbble.com behance.net canva.com framer.com",
        "design typography figma ux ui wireframe prototype រចនា ឌីហ្សាញ 设计 排版 界面 原型",
    ),
    (
        "News",
        "newspaper",
        "#B91C1C",
        "reuters.com apnews.com bbc.com",
        "news politics headline ព័ត៌មាន 新闻 时事 头条",
    ),
    (
        "Finance",
        "wallet",
        "#047857",
        "investopedia.com finance.yahoo.com",
        "finance investing stocks budget ហិរញ្ញវត្ថុ វិនិយោគ ភាគហ៊ុន 金融 理财 投资 股票 基金",
    ),
    (
        "Entertainment",
        "play",
        "#C2410C",
        "youtube.com youtu.be netflix.com",
        "movie music video entertainment កម្សាន្ត ភាពយន្ត ចម្រៀង រឿង 娱乐 电影 音乐 小说 动漫",
    ),
    (
        "Social Media",
        "users",
        "#4F46E5",
        "instagram.com x.com twitter.com reddit.com",
        "social influencer បណ្តាញសង្គម 社交媒体 网红 博主",
    ),
    (
        "Productivity",
        "check-square",
        "#0F766E",
        "notion.so notion.com trello.com todoist.com raindrop.io",
        "productivity workflow planner bookmark bookmarks obsidian notes ផលិតភាព 效率 笔记 书签 工作流 计划",
    ),
    (
        "Shopping",
        "shopping-bag",
        "#9333EA",
        "amazon.com ebay.com etsy.com",
        "shopping deal coupon ទិញទំនិញ 购物 优惠 折扣 电商",
    ),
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
    raw_sources = [(value.casefold(), weight) for value, weight in signals if value]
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
            if any(ord(ch) > 127 for ch in key):
                # Scripts such as Khmer (combining marks) and Chinese need raw substring matching.
                needle = key.casefold()
                evidence = sum(weight for source, weight in raw_sources if needle in source)
                score += evidence
                continue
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


TAG_RULES = (
    ("Python", ("python",)),
    ("JavaScript", ("javascript", "js")),
    ("TypeScript", ("typescript",)),
    ("React", ("react", "reactjs", "nextjs", "jsx")),
    ("AI", ("ai", "llm", "gpt", "chatgpt", "openai", "anthropic", "prompt", "prompts", "nano-banana", "aiagents", "aiengineer", "人工智能", "大模型", "提示词", "提示詞", "បញ្ញាសិប្បនិម្មិត")),
    ("Claude", ("claude",)),
    ("MCP", ("mcp",)),
    ("Coding", ("coding", "programming", "webdev", "developer", "សរសេរកូដ", "编程")),
    ("Beginner", ("beginner", "beginners", "入門", "入门", "អ្នកចាប់ផ្តើម")),
    ("Tutorial", ("tutorial", "course", "guide", "how to", "មេរៀន", "教程")),
    ("Design", ("design", "figma", "ui", "ux", "រចនា", "设计")),
    ("Docker", ("docker", "kubernetes")),
    ("SQL", ("sql", "database", "postgres", "postgresql")),
    ("Obsidian", ("obsidian",)),
    ("Productivity", ("productivity", "workflow", "notes", "效率")),
    ("Finance", ("finance", "investing", "stocks", "金融", "投资", "ហិរញ្ញវត្ថុ")),
    ("Business", ("business", "startup", "strategy", "商业", "创业", "អាជីវកម្ម")),
)


def suggest_tags(text: str, *, limit: int = 4) -> list[str]:
    if not text:
        return []
    raw = text.casefold()
    padded = f" {' '.join(words(text))} "
    token_list = padded.split()
    matched = []
    for label, keys in TAG_RULES:
        for key in keys:
            if any(ord(ch) > 127 for ch in key):
                hit = key.casefold() in raw
            elif " " in key:
                hit = f" {key} " in padded
            elif key in COMPOUND_KEYWORDS:
                hit = f" {key} " in padded or any(key in tok for tok in token_list)
            else:
                hit = f" {key} " in padded
            if hit:
                matched.append(label)
                break
        if len(matched) >= limit:
            return matched
    # Fall back to explicit hashtags in the video caption/title if slots remain.
    seen = {t.casefold() for t in matched}
    for hashtag in re.findall(r"#([A-Za-z0-9_]{2,32})", text):
        if hashtag.casefold() not in seen:
            seen.add(hashtag.casefold())
            matched.append(hashtag)
            if len(matched) >= limit:
                break
    return matched
