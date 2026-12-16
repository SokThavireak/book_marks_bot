"""Smart Custom Folders: keyword extraction, content matching, personalized learning, and auto-folder suggestions."""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit

from sqlalchemy import select

from .bookmark_sources import clip_identity, is_facebook_video, youtube_video_id
from .categorization import RULES, rank_categories, words
from .models import Bookmark, Category, DismissedFolderSuggestion, FolderDecision
from .page_metadata import EMPTY_PAGE, PageMetadata
from .translate import translate_to_english

STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "in", "into", "is", "it",
    "my", "of", "on", "or", "our", "the", "this", "that", "to", "with", "your", "about", "all",
    "bookmark", "bookmarks", "folder", "folders", "link", "links", "list", "misc", "other",
    "others", "saved", "stuff", "thing", "things", "tool", "tools", "video", "videos", "web",
    "www", "http", "https", "com", "org", "net", "watch", "share", "reel", "reels", "shorts",
    "facebook", "tiktok", "youtube", "instagram", "twitter", "reddit",
}

GENERIC_FOLDER_NAMES = {
    "my stuff",
    "stuff",
    "learning",
    "my learning",
    "other",
    "others",
    "misc",
    "miscellaneous",
    "general",
    "inbox",
    "saved",
    "bookmarks",
    "my bookmarks",
    "videos",
    "watch later",
    "reading list",
    "unsorted",
    "collection",
    "my collection",
}

DOMAIN_SYNONYMS = {
    "ai": ("artificial intelligence", "ai", "llm", "gpt", "chatgpt", "claude", "gemini", "prompt", "prompts", "nano-banana", "midjourney", "image generation", "automation", "agent"),
    "artificial intelligence": ("ai", "llm", "gpt", "chatgpt", "claude", "gemini", "prompt", "prompts", "nano-banana", "image generation", "automation"),
    "coding": ("coding", "programming", "python", "javascript", "typescript", "react", "software", "developer", "code", "algorithm", "webdev", "tutorial"),
    "programming": ("coding", "programming", "python", "javascript", "typescript", "react", "software", "developer", "code", "sql", "api"),
    "fitness": ("fitness", "workout", "workouts", "exercise", "gym", "cardio", "strength", "training", "hiit", "yoga", "pilates", "running", "muscle", "health"),
    "workout": ("fitness", "workout", "exercise", "gym", "cardio", "strength", "training", "muscle"),
    "cooking": ("cooking", "recipe", "recipes", "food", "kitchen", "baking", "meal", "chef", "dish", "ingredients", "ทำอาหาร", "อาหาร", "สูตรอาหาร"),
    "recipe": ("cooking", "recipe", "recipes", "food", "kitchen", "meal", "dish"),
    "marketing": ("marketing", "branding", "seo", "advertising", "ads", "social media", "growth", "campaign", "sales", "content marketing", "ទីផ្សារ"),
    "ទីផ្សារ": ("marketing", "branding", "seo", "advertising", "ads", "growth", "campaign", "sales", "ទីផ្សារ"),
    "ធ្វើម្ហូប": ("cooking", "recipe", "food", "kitchen", "meal", "ធ្វើម្ហូប"),
    "ทำอาหาร": ("cooking", "recipe", "food", "kitchen", "meal", "ทำอาหาร"),
    "design": ("design", "ui", "ux", "figma", "typography", "graphic design", "wireframe", "branding", "canva", "illustration"),
    "finance": ("finance", "investing", "stocks", "budget", "crypto", "trading", "money", "wealth", "savings"),
    "business": ("business", "startup", "entrepreneur", "strategy", "management", "leadership", "saas"),
}

KEY_PHRASES = (
    "artificial intelligence",
    "image generation",
    "machine learning",
    "deep learning",
    "web development",
    "graphic design",
    "digital marketing",
    "content marketing",
    "personal finance",
    "nano banana",
    "data science",
    "ui ux",
    "social media",
)

TOPIC_CLUSTERS = (
    ("ai-image-generation", "AI Image Generation", ("image generation", "nano banana", "nano-banana", "midjourney", "stable diffusion", "flux", "prompt", "prompts", "dall-e", "ideogram", "ai image", "ai art")),
    ("ai-agents", "AI Agents & Automation", ("ai agent", "ai agents", "aiagents", "mcp", "claude code", "codex", "automation", "workflow", "langchain", "rag")),
    ("python-programming", "Python Programming", ("python", "django", "fastapi", "pandas", "pytest", "flask")),
    ("web-development", "Web Development", ("react", "nextjs", "typescript", "javascript", "tailwind", "css", "html", "frontend", "backend", "webdev")),
    ("fitness-workouts", "Fitness & Workouts", ("fitness", "workout", "workouts", "exercise", "gym", "cardio", "hiit", "yoga", "strength", "running")),
    ("cooking-recipes", "Cooking & Recipes", ("cooking", "recipe", "recipes", "baking", "kitchen", "chef", "ingredients", "meal prep", "ทำอาหาร", "สูตรอาหาร", "ធ្វើម្ហូប")),
    ("digital-marketing", "Digital Marketing", ("marketing", "seo", "branding", "ads", "campaign", "growth", "copywriting", "ទីផ្សារ")),
    ("personal-finance", "Personal Finance", ("investing", "stocks", "budget", "dividend", "etf", "portfolio", "crypto", "savings")),
    ("ui-ux-design", "UI & UX Design", ("figma", "wireframe", "prototype", "typography", "ux", "ui design", "design system")),
)


@dataclass(frozen=True)
class FolderRecommendation:
    category: dict
    score: float
    reason: str
    is_custom: bool
    matched_terms: tuple[str, ...] = ()


@dataclass(frozen=True)
class NewFolderSuggestion:
    topic_key: str
    name: str
    count: int
    bookmark_ids: tuple[int, ...]
    sample_titles: tuple[str, ...]


def is_generic_folder(name: str) -> bool:
    leaf = name.split("/")[-1].strip().casefold()
    return name.strip().casefold() in GENERIC_FOLDER_NAMES or leaf in GENERIC_FOLDER_NAMES


def tokenize_terms(text: str) -> list[str]:
    if not text:
        return []
    raw = text.casefold()
    tokens = [w for w in words(raw) if len(w) >= 2 and w not in STOPWORDS]
    non_ascii = re.findall(r"[\u0e00-\u0e7f\u1780-\u17ff\u3040-\u30ff\u4e00-\u9fff\uac00-\ud7af]{2,}", raw)
    return list(dict.fromkeys(tokens + non_ascii))


def extract_folder_keywords(name: str, description: str = "", explicit_keywords: str = "") -> list[str]:
    """Automatically extract relevant keywords from folder name, description, and explicit keywords."""
    found: list[str] = [p.strip() for p in explicit_keywords.split(",") if p.strip()] if explicit_keywords else []
    translated_name = translate_to_english(name) if any(ord(c) > 127 for c in name) else ""
    translated_desc = translate_to_english(description) if any(ord(c) > 127 for c in description) else ""
    text = " ".join(filter(None, (name, translated_name, description, translated_desc)))
    low = text.casefold()

    for phrase in KEY_PHRASES:
        if phrase in low:
            found.append(phrase)
    for key, synonyms in DOMAIN_SYNONYMS.items():
        hit = (key in low) if any(ord(c) > 127 for c in key) else bool(re.search(rf"\b{re.escape(key)}\b", low))
        if hit and (not is_generic_folder(name) or description):
            found.extend(synonyms[:6])
    name_source = "" if is_generic_folder(name) else f"{name} {translated_name}"
    for token in tokenize_terms(f"{name_source} {description} {translated_desc}"):
        if len(token) >= 2:
            found.append(token)

    deduped = []
    seen = set()
    for item in found:
        cleaned = " ".join(item.split())
        key = cleaned.casefold()
        if cleaned and key not in seen and key not in STOPWORDS:
            seen.add(key)
            deduped.append(cleaned)
    return deduped[:24]


def _parse_keyword_list(text: str | None) -> list[str]:
    if not text:
        return []
    return [part.strip() for part in text.split(",") if part.strip()]


def _cosine_similarity(vec_a: Counter, vec_b: Counter, idf: dict[str, float]) -> float:
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a) & set(vec_b)
    if not common:
        return 0.0
    dot = sum(vec_a[t] * vec_b[t] * (idf.get(t, 1.0) ** 2) for t in common)
    norm_a = math.sqrt(sum((c * idf.get(t, 1.0)) ** 2 for t, c in vec_a.items()))
    norm_b = math.sqrt(sum((c * idf.get(t, 1.0)) ** 2 for t, c in vec_b.items()))
    return dot / (norm_a * norm_b) if norm_a and norm_b else 0.0


def _bookmark_terms(url: str, context: str, page: PageMetadata, tags: tuple[str, ...] = ()) -> tuple[str, Counter]:
    raw_text = " ".join(filter(None, (page.title, page.description, page.headings, context, " ".join(tags))))
    translated = translate_to_english(raw_text) if any(ord(c) > 127 for c in raw_text) else ""
    full = " ".join(filter(None, (raw_text, translated, url)))
    tokens = tokenize_terms(full)
    low = full.casefold()
    for phrase in KEY_PHRASES:
        if phrase in low:
            tokens.append(phrase)
    return low, Counter(tokens)


def extract_decision_terms(title: str, description: str = "", url: str = "", tags: tuple[str, ...] = ()) -> str:
    """Compact, privacy-safe normalized terms stored in folder_decisions (no video copies)."""
    _, counts = _bookmark_terms(url, "", PageMetadata(title=title, description=description), tags)
    return ",".join(term for term, _ in counts.most_common(16))


def record_decision(
    db,
    uid: int,
    *,
    action: str,
    bookmark_id: int | None = None,
    suggested_category_id: int | None = None,
    chosen_category_id: int | None = None,
    terms: str = "",
):
    if action not in {"accepted", "rejected", "manual", "moved", "created", "skipped"}:
        return
    db.add(
        FolderDecision(
            user_id=uid,
            bookmark_id=bookmark_id,
            action=action,
            suggested_category_id=suggested_category_id,
            chosen_category_id=chosen_category_id,
            terms=terms[:600],
        )
    )


def recommend_folders(
    db,
    uid: int,
    categories: list[dict],
    url: str,
    context: str = "",
    page: PageMetadata = EMPTY_PAGE,
    tags: tuple[str, ...] = (),
    *,
    limit: int = 3,
) -> list[FolderRecommendation]:
    """Rank top relevant folders combining custom folder metadata, TF-IDF similarity, user history, and defaults."""
    eligible = [c for c in categories if not c.get("site_key")]
    if not eligible:
        return []

    content_low, content_vec = _bookmark_terms(url, context, page, tags)
    if not content_vec and not url:
        return []

    folder_bookmarks: dict[int, list[str]] = defaultdict(list)
    rows = db.execute(
        select(Bookmark.category_id, Bookmark.title, Bookmark.description)
        .where(
            Bookmark.user_id == uid,
            Bookmark.category_id.is_not(None),
            Bookmark.category_chosen.is_(True),
        )
        .order_by(Bookmark.created_at.desc())
        .limit(200)
    ).all()
    for cid, b_title, b_desc in rows:
        folder_bookmarks[cid].append(f"{b_title or ''} {(b_desc or '')[:200]}")

    decisions = db.scalars(
        select(FolderDecision)
        .where(FolderDecision.user_id == uid)
        .order_by(FolderDecision.created_at.desc())
        .limit(300)
    ).all()

    # A video host alone is not evidence for Entertainment or Social Media.
    parts = urlsplit(url)
    video = youtube_video_id(parts) or is_facebook_video(parts) or clip_identity(url)
    default_scores = dict(rank_categories("" if video else url, context, page))

    folder_profiles: dict[int, Counter] = {}
    folder_history_vecs: dict[int, Counter] = {}
    doc_freq: Counter = Counter()

    for cat in eligible:
        cid = cat["id"]
        is_custom = cat["user_id"] is not None
        name = cat["name"]
        desc = cat.get("description") or ""
        explicit_kw = _parse_keyword_list(cat.get("keywords"))
        auto_kw = _parse_keyword_list(cat.get("auto_keywords"))
        if is_custom and not auto_kw:
            auto_kw = extract_folder_keywords(name, desc, cat.get("keywords") or "")

        profile_tokens: list[str] = []
        if is_custom:
            if not is_generic_folder(name):
                profile_tokens.extend(tokenize_terms(name))
            profile_tokens.extend(tokenize_terms(desc))
            for kw in explicit_kw + auto_kw:
                profile_tokens.append(kw.casefold())
                profile_tokens.extend(tokenize_terms(kw))
        else:
            rule = next((r for r in RULES if r[0] == name), None)
            if rule:
                profile_tokens.extend(tokenize_terms(f"{name} {rule[4]}"))

        hist_tokens = tokenize_terms(" ".join(folder_bookmarks.get(cid, [])))
        folder_history_vecs[cid] = Counter(hist_tokens)
        combined = Counter(profile_tokens) + Counter(hist_tokens)
        folder_profiles[cid] = combined
        for token in set(combined):
            doc_freq[token] += 1

    num_docs = max(len(eligible), 1)
    idf = {t: math.log((num_docs + 1) / (df + 1)) + 1.0 for t, df in doc_freq.items()}

    results: list[FolderRecommendation] = []
    for cat in eligible:
        cid = cat["id"]
        is_custom = cat["user_id"] is not None
        name = cat["name"]
        desc = cat.get("description") or ""
        explicit_kw = _parse_keyword_list(cat.get("keywords"))
        auto_kw = _parse_keyword_list(cat.get("auto_keywords"))
        if is_custom and not auto_kw:
            auto_kw = extract_folder_keywords(name, desc, cat.get("keywords") or "")

        score = 0.0
        reasons: list[str] = []
        matched_terms: list[str] = []

        if is_custom:
            generic = is_generic_folder(name)
            all_kw = list(dict.fromkeys(explicit_kw + auto_kw))
            kw_hits = []
            for kw in all_kw:
                kw_low = kw.casefold()
                if len(kw_low) < 2 or kw_low in STOPWORDS:
                    continue
                if any(ord(c) > 127 for c in kw_low) or " " in kw_low:
                    hit = kw_low in content_low
                else:
                    hit = kw_low in content_vec
                if hit:
                    kw_hits.append(kw)
                    score += 3.5 if kw in explicit_kw else 2.2
            if kw_hits:
                matched_terms.extend(kw_hits[:4])
                if desc:
                    reasons.append("matches your folder description and keywords")
                elif explicit_kw:
                    reasons.append("matches your folder keywords")
                else:
                    reasons.append("matches your custom folder topic")

            if not generic:
                translated_name = translate_to_english(name) if any(ord(c) > 127 for c in name) else ""
                name_tokens = tokenize_terms(f"{name} {translated_name}")
                name_hits = [
                    t for t in name_tokens
                    if t in content_vec or (any(ord(c) > 127 for c in t) and t in content_low)
                ]
                if name_hits:
                    score += 3.0 * min(len(name_hits), 2)
                    matched_terms.extend(name_hits[:3])

            sim_profile = _cosine_similarity(content_vec, folder_profiles[cid], idf)
            if sim_profile >= 0.08:
                score += sim_profile * 10.0
            sim_history = _cosine_similarity(content_vec, folder_history_vecs[cid], idf)
            if sim_history >= 0.10:
                score += sim_history * 12.0
                reasons.append("matches previously saved bookmarks in this folder")
        else:
            base = default_scores.get(name, 0)
            if base:
                score += float(base)
                reasons.append(f"matches {name} topic keywords")

        pos_hits = 0
        pos_weight = 0.0
        neg_weight = 0.0
        for dec in decisions:
            dec_terms = set(_parse_keyword_list(dec.terms))
            if not dec_terms:
                continue
            overlap = len(dec_terms & set(content_vec))
            if overlap == 0:
                continue
            ratio = overlap / max(min(len(dec_terms), len(content_vec)), 1)
            if dec.chosen_category_id == cid and dec.action in {"accepted", "manual", "moved", "created"}:
                pos_hits += 1
                weight = 2.0 if dec.action in {"manual", "moved", "created"} else 1.0
                pos_weight += weight * ratio
            if dec.suggested_category_id == cid and dec.action in {"rejected", "skipped"}:
                penalty = 1.5 if dec.action == "rejected" else 0.5
                neg_weight += penalty * ratio

        if pos_hits >= 2 or (pos_hits == 1 and pos_weight >= 1.2):
            score += min(pos_weight * 4.0, 14.0)
            reasons.append("learned from your previous folder choices")
        if neg_weight > 0:
            score = max(0.0, score - min(neg_weight * 3.0, 8.0))

        min_threshold = 3.0 if is_custom else 2.0
        if score < min_threshold:
            continue

        if is_custom and score >= 4.0:
            score = score * 1.35 + 2.5

        unique_terms = tuple(dict.fromkeys(matched_terms))[:4]
        if reasons:
            reason_text = "; ".join(dict.fromkeys(reasons)).capitalize()
            if unique_terms:
                reason_text += f" ({', '.join(unique_terms[:3])})"
            reason_text += "."
        else:
            reason_text = f"Matches {name}."

        results.append(
            FolderRecommendation(
                category=cat,
                score=round(score, 2),
                reason=reason_text,
                is_custom=is_custom,
                matched_terms=unique_terms,
            )
        )

    results.sort(key=lambda r: (-r.score, not r.is_custom, r.category["name"].casefold()))
    return results[:limit]


def detect_new_folder_suggestions(db, uid: int, *, threshold: int = 5) -> list[NewFolderSuggestion]:
    """Detect when a user has >=5 distinct bookmarks on a similar topic without a suitable custom folder."""
    dismissed = set(
        db.scalars(
            select(DismissedFolderSuggestion.topic_key).where(DismissedFolderSuggestion.user_id == uid)
        )
    )
    custom_categories = db.scalars(
        select(Category).where(Category.user_id == uid, Category.site_key.is_(None))
    ).all()
    existing_custom_text = " ".join(
        f"{c.name} {c.description or ''} {c.keywords or ''} {c.auto_keywords or ''}"
        for c in custom_categories
    ).casefold()
    existing_names = {c.name_key for c in custom_categories}

    bookmarks = db.scalars(
        select(Bookmark)
        .where(Bookmark.user_id == uid)
        .order_by(Bookmark.created_at.desc())
        .limit(300)
    ).all()

    seen_identities: set[str] = set()
    cluster_hits: dict[str, list[Bookmark]] = defaultdict(list)

    for b in bookmarks:
        if b.category_chosen and b.category_id is not None:
            continue
        identity = b.clip_identity or b.normalized_url
        if identity in seen_identities:
            continue
        seen_identities.add(identity)

        tag_names = " ".join(t.name for t in (b.tags or []))
        content = f"{b.title or ''} {b.description or ''} {tag_names}".casefold()
        for topic_key, folder_name, terms in TOPIC_CLUSTERS:
            if topic_key in dismissed or folder_name.casefold() in existing_names:
                continue
            if any(
                (t in content if (" " in t or any(ord(c) > 127 for c in t)) else bool(re.search(rf"\b{re.escape(t)}\b", content)))
                for t in terms
            ):
                cluster_hits[topic_key].append(b)

    suggestions: list[NewFolderSuggestion] = []
    cluster_meta = {k: (name, terms) for k, name, terms in TOPIC_CLUSTERS}
    for topic_key, matched_bookmarks in cluster_hits.items():
        if len(matched_bookmarks) < threshold:
            continue
        folder_name, terms = cluster_meta[topic_key]
        if sum(1 for t in terms if t in existing_custom_text) >= 2:
            continue
        suggestions.append(
            NewFolderSuggestion(
                topic_key=topic_key,
                name=folder_name,
                count=len(matched_bookmarks),
                bookmark_ids=tuple(b.id for b in matched_bookmarks),
                sample_titles=tuple((b.title or b.url)[:80] for b in matched_bookmarks[:3]),
            )
        )
    suggestions.sort(key=lambda s: -s.count)
    return suggestions[:3]
