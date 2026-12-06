"""新华网科技：停更旧 RSS，改为解析科技频道索引页。"""

import re

from .html_list import items_from_html_list

SLUG = "xinhua-tech"
DISPLAY_NAME = "新华网科技"
KIND = "media"
HOMEPAGE = "https://www.news.cn/tech/"
FEED_URL = "https://www.news.cn/tech/"
WEIGHT = 0.8

_LINK_RE = re.compile(r"/tech/\d{8}/[0-9a-f]+/c\.html$")
_DATE_RE = re.compile(r"/tech/(?P<year>\d{4})(?P<month>\d{2})(?P<day>\d{2})/")


def fetch(limit: int = 20):
    return items_from_html_list(
        FEED_URL,
        limit=limit,
        lang="zh",
        link_re=_LINK_RE,
        date_pattern=_DATE_RE,
        candidate_limit=80,
    )
