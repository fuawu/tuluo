"""量子位 RSS。

RSS 是接入中文科技媒体最省事的方式：标准 XML、字段齐全、没有反爬。
注意：机器之心的 /rss 目前返回的是 HTML 页面（feed 已失效），
所以这里只用量子位；以后要加机器之心得换别的路子。
"""

import html
import re
from datetime import UTC, datetime

import feedparser

from .base import RawItem

SLUG = "qbitai"
DISPLAY_NAME = "量子位"
KIND = "media"
HOMEPAGE = "https://www.qbitai.com/"
FEED_URL = "https://www.qbitai.com/feed"
WEIGHT = 0.7

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def _plain_text(raw: str) -> str:
    text = _TAG_RE.sub(" ", raw or "")
    return html.unescape(_SPACE_RE.sub(" ", text)).strip()


def fetch(limit: int = 30) -> list[RawItem]:
    parsed = feedparser.parse(FEED_URL)
    items: list[RawItem] = []
    for entry in parsed.entries[:limit]:
        title = _plain_text(entry.get("title", ""))
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        if entry.get("published_parsed"):
            published = datetime(*entry.published_parsed[:6], tzinfo=UTC)
        else:
            published = datetime.now(UTC)
        items.append(
            RawItem(
                url=link,
                title=title,
                excerpt=_plain_text(entry.get("summary", ""))[:500],
                published_at=published,
            )
        )
    return items
