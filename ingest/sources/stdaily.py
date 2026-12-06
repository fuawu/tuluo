"""科技日报：官方科技媒体，索引页比 RSS 可靠。"""

import re

from .html_list import items_from_html_list

SLUG = "stdaily"
DISPLAY_NAME = "科技日报"
KIND = "media"
HOMEPAGE = "https://www.stdaily.com/"
FEED_URL = "https://www.stdaily.com/"
WEIGHT = 0.8

_LINK_RE = re.compile(r"/web/(?:[a-z]+/)?\d{4}-\d{2}/\d{2}/content_\d+\.html$")
_DATE_RE = re.compile(r"/(?P<year>\d{4})-(?P<month>\d{2})/(?P<day>\d{2})/")


def fetch(limit: int = 20):
    return items_from_html_list(
        FEED_URL,
        limit=limit,
        lang="zh",
        link_re=_LINK_RE,
        date_pattern=_DATE_RE,
        candidate_limit=80,
        encoding="utf-8",
    )
