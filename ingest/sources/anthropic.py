"""Anthropic News：没有 RSS，抓索引页并从文章页取日期。"""

import re

from .html_list import items_from_html_list

SLUG = "anthropic"
DISPLAY_NAME = "Anthropic News"
KIND = "official"
HOMEPAGE = "https://www.anthropic.com/"
FEED_URL = "https://www.anthropic.com/news"
WEIGHT = 0.8

_LINK_RE = re.compile(r"/news/[a-z0-9-]+/?$")
_EXCLUDE_RE = re.compile(
    r"/news/(?:announcements|features|product|policy|security|"
    r"safeguards|partnerships)/?$"
)
_DETAIL_DATE_RE = re.compile(r'"datePublished":"(?P<date>\d{4}-\d{2}-\d{2})')


def fetch(limit: int = 20):
    return items_from_html_list(
        FEED_URL,
        limit=limit,
        lang="en",
        link_re=_LINK_RE,
        exclude_re=_EXCLUDE_RE,
        detail_date_pattern=_DETAIL_DATE_RE,
        candidate_limit=30,
    )
