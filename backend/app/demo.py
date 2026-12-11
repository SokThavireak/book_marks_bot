"""Explicit local demo setup. Run after applying migrations."""

import argparse
import os

from .auth import issue_token
from .db import SessionLocal
from .service import create_bookmark, get_or_create_user, list_categories

SAMPLES = [
    ("https://openai.com", "OpenAI research", "Artificial Intelligence", ["research"]),
    ("https://github.com", "GitHub", "Programming", ["development"]),
    ("https://www.figma.com", "Figma design tools", "Design", ["design"]),
    ("https://www.youtube.com", "YouTube", "Entertainment", []),
    ("https://www.coursera.org", "Coursera courses", "Education", ["learning"]),
    ("https://www.notion.so", "Notion workspace", "Productivity", []),
    ("https://www.reuters.com", "Reuters news", "News", []),
    ("https://stackoverflow.com", "Stack Overflow", "Programming", ["development"]),
    ("https://www.amazon.com", "Amazon", None, []),
    ("https://hbr.org", "Harvard Business Review", "Business", ["reading"]),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--token-only", action="store_true", help="Print the login token for local testing"
    )
    args = parser.parse_args()
    with SessionLocal() as db:
        user = get_or_create_user(db, -1, first_name="Demo")
        categories = {c["name"]: c["id"] for c in list_categories(db, user.id)}
        for index, (url, title, category, tags) in enumerate(SAMPLES):
            create_bookmark(
                db,
                user.id,
                url,
                title=title,
                category_id=categories.get(category),
                tags=tags,
                is_favorite=index in (0, 2),
            )
        token = issue_token(db, user.id)
    base = os.getenv("DASHBOARD_URL", "http://localhost:8000").rstrip("/")
    print(token if args.token_only else f"{base}/#token={token}")


if __name__ == "__main__":
    main()
