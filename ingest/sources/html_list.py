"""从没有 RSS 的新闻索引页抓标题链接。

只解析索引页上的 <a>，不读正文；日期优先从链接路径或文章页的
datePublished 取，取不到才退回当前时间。适合权威站点已经停掉 RSS 的情况。
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta, timezone
from html.parser import HTMLParser
from urllib.parse import urljoin

import requests

from .base import RawItem

_WS_RE = re.compile(r"\s+")
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; tuluo-html-ingest/1.0)"}


class _AnchorParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._href: str | None = None
        self._buf: list[str] = []
        self.links: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href is not None:
            text = _WS_RE.sub(" ", "".join(self._buf)).strip()
            if text:
                self.links.append((text, self._href))
            self._href = None
            self._buf = []


def _published_from_url(
    href: str, pattern: re.Pattern[str], tz_offset_hours: int
) -> datetime | None:
    match = pattern.search(href)
    if not match:
        return None
    try:
        local = datetime(
            int(match.group("year")),
            int(match.group("month")),
            int(match.group("day")),
            tzinfo=timezone(timedelta(hours=tz_offset_hours)),
        )
    except (ValueError, IndexError):
        return None
    return local.astimezone(UTC)


def _published_from_detail(
    url: str,
    pattern: re.Pattern[str],
    timeout: int,
    encoding: str,
    tz_offset_hours: int = 0,
) -> datetime | None:
    try:
        response = requests.get(url, headers=_HEADERS, timeout=(8, timeout))
        response.raise_for_status()
        response.encoding = encoding
    except requests.RequestException:
        return None
    match = pattern.search(response.text)
    if not match:
        return None
    raw = match.group("date").replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone(timedelta(hours=tz_offset_hours)))
    return parsed.astimezone(UTC)


def items_from_html_list(
    page_url: str,
    *,
    limit: int,
    lang: str,
    link_re: re.Pattern[str],
    exclude_re: re.Pattern[str] | None = None,
    title_re: re.Pattern[str] | None = None,
    date_pattern: re.Pattern[str] | None = None,
    detail_date_pattern: re.Pattern[str] | None = None,
    tz_offset_hours: int = 8,
    detail_tz_offset_hours: int = 0,
    timeout: int = 20,
    encoding: str = "utf-8",
    candidate_limit: int | None = None,
) -> list[RawItem]:
    """从索引页取最多 limit 条；没有可用链接时抛异常，避免静默变空。"""
    try:
        response = requests.get(page_url, headers=_HEADERS, timeout=(10, timeout))
        response.raise_for_status()
        response.encoding = encoding
    except requests.RequestException as exc:
        raise RuntimeError(f"索引页抓取失败：{page_url}（{exc}）") from exc

    parser = _AnchorParser()
    parser.feed(response.text)

    picked: list[tuple[str, str]] = []
    seen: set[str] = set()
    for title, href in parser.links:
        if not href or href.startswith(("#", "javascript:", "mailto:")):
            continue
        absolute = urljoin(page_url, href)
        if absolute.startswith("http://"):
            absolute = "https://" + absolute[len("http://") :]
        if not link_re.search(absolute):
            continue
        if exclude_re is not None and exclude_re.search(absolute):
            continue
        if title_re is not None and not title_re.search(title):
            continue
        if absolute in seen:
            continue
        seen.add(absolute)
        picked.append((title, absolute))
        if len(picked) >= max(limit, candidate_limit or limit):
            break

    if not picked:
        raise RuntimeError(f"索引页里没有匹配的链接：{page_url}")

    items: list[RawItem] = []
    for title, url in picked:
        published: datetime | None = None
        if date_pattern is not None:
            published = _published_from_url(url, date_pattern, tz_offset_hours)
        if published is None and detail_date_pattern is not None:
            published = _published_from_detail(
                url,
                detail_date_pattern,
                timeout,
                encoding,
                detail_tz_offset_hours,
            )
        items.append(
            RawItem(
                url=url,
                title=title,
                excerpt="",
                published_at=published or datetime.now(UTC),
                lang=lang,
            )
        )
    items.sort(key=lambda item: item.published_at, reverse=True)
    return items[:limit]