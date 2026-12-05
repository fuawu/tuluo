"""通用 RSS / Atom 拉取。

媒体源大多只是标准 feed，没必要每个来源抄一遍解析逻辑。
加一个新的媒体来源 = 三行常量 + 一次 fetch() 调用。
"""

import html
import re
from datetime import UTC, datetime

import feedparser

from .base import RawItem

_TAG_RE = re.compile(r"<[^>]+>")
_SPACE_RE = re.compile(r"\s+")


def plain_text(raw: str) -> str:
    """去掉 HTML 标签、还原转义字符、压缩空白。存摘要用。"""
    text = _TAG_RE.sub(" ", raw or "")
    return html.unescape(_SPACE_RE.sub(" ", text)).strip()


def items_from_feed(url: str, limit: int, lang: str) -> list[RawItem]:
    """拉一个 feed 并转成 RawItem。

    没有条目时抛异常，而不是安静地返回空列表——feed 挂了必须在上游日志里
    看得见，否则会出现"每天跑成功、数据却越来越少"这种最难查的问题。
    """
    parsed = feedparser.parse(url)
    if not parsed.entries:
        raise RuntimeError(f"feed 里没有条目：{url}")

    items: list[RawItem] = []
    for entry in parsed.entries[:limit]:
        title = plain_text(entry.get("title", ""))
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        published = datetime(*stamp[:6], tzinfo=UTC) if stamp else datetime.now(UTC)
        items.append(
            RawItem(
                url=link,
                title=title,
                excerpt=plain_text(entry.get("summary", ""))[:500],
                published_at=published,
                lang=lang,
            )
        )
    return items
