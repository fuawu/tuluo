"""TechCrunch 的 AI 频道。媒体源，权重 0.7。

除了 RSS，TechCrunch 还开着 WordPress REST API，能按时间区间翻页取历史，
所以它是第二个能回填的数据源。它必须存在：只有一个源时，规则里的"新来源
跟进"永远不成立，里程碑就永远确认不了。
"""

import html
import re
from datetime import UTC, datetime

import requests

from .base import RawItem
from .feed import items_from_feed

SLUG = "techcrunch"
DISPLAY_NAME = "TechCrunch AI"
KIND = "media"
HOMEPAGE = "https://techcrunch.com/category/artificial-intelligence/"
FEED_URL = "https://techcrunch.com/category/artificial-intelligence/feed/"
WEIGHT = 0.7

WP_API = "https://techcrunch.com/wp-json/wp/v2/posts"
MAX_PAGES = 5

# 用词边界，否则 "said" / "email" 里的 ai 也会命中。
_AI_RE = re.compile(
    r"\b(ai|openai|anthropic|chatgpt|claude|gemini|llm|llms|copilot|nvidia|"
    r"hugging\s?face|machine learning)\b",
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")


def _plain(raw: str) -> str:
    return html.unescape(_TAG_RE.sub("", raw)).strip()


def _looks_ai(title: str, excerpt: str) -> bool:
    """WP 的 search 参数连正文一起搜，噪音太大；拉整段再按标题+摘要筛。"""
    return bool(_AI_RE.search(f"{title} {excerpt}"))


def fetch(limit: int = 30) -> list[RawItem]:
    return items_from_feed(FEED_URL, limit=limit, lang="en")


def fetch_range(start: datetime, end: datetime, limit: int = 100) -> list[RawItem]:
    items: list[RawItem] = []
    page = 1
    while len(items) < limit and page <= MAX_PAGES:
        resp = requests.get(
            WP_API,
            params={
                "after": start.strftime("%Y-%m-%dT%H:%M:%S"),
                "before": end.strftime("%Y-%m-%dT%H:%M:%S"),
                "per_page": 100,
                "page": page,
                "orderby": "date",
                "order": "desc",
                "_fields": "link,title,excerpt,date_gmt",
            },
            timeout=25,
        )
        if resp.status_code == 400:
            # 翻过最后一页时 WP 返回 400，不是错误
            break
        resp.raise_for_status()
        posts = resp.json()
        if not posts:
            break
        for post in posts:
            title = _plain(post.get("title", {}).get("rendered", ""))
            excerpt = _plain(post.get("excerpt", {}).get("rendered", ""))[:500]
            if not title or not _looks_ai(title, excerpt):
                continue
            published = datetime.strptime(post["date_gmt"], "%Y-%m-%dT%H:%M:%S")
            items.append(
                RawItem(
                    url=post["link"],
                    title=title,
                    excerpt=excerpt,
                    published_at=published.replace(tzinfo=UTC),
                    lang="en",
                )
            )
        page += 1
    return items[:limit]
