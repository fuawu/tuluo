"""URL 与标题归一化：聚类的前置条件。

为什么不在原始 url 上直接去重：同一篇文章常被加上 utm_source、ref、
fbclid 这类跟踪参数，换个渠道转发一次就变成"另一篇文章"。归一化之后，
同一篇原文只有一个身份。

标题则被切成 token 集合：中文取字二元组（"发布" -> {"发布"}，
"正式发布" -> {"正式", "式发", "发布"}），英文和数字取整词。
选二元组而不是分词，是因为中文分词要引依赖、要维护词典，
而二元组对"同一件事的不同写法"已经够用。
"""

from __future__ import annotations

import re
import unicodedata
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# 这些参数只影响"你从哪点进来的"，不影响文章内容，一律丢掉。
_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "utm_id",
    "fbclid",
    "gclid",
    "spm",
    "ref",
    "ref_src",
    "share_source",
    "from",
}

_CJK = re.compile(r"[\u4e00-\u9fff]")
_SEPARATORS = re.compile(r"[^\w\u4e00-\u9fff]+")


_HN_PREFIX_RE = re.compile(r"^(show|ask|tell)\s+hn\s*[:：]?\s*", re.IGNORECASE)


def clean_title(title: str) -> str:
    """去掉标题里的版面口径（Show HN: / Ask HN:），只留内容。

    这些前缀每篇都有，会让向量互相靠近：阈值 0.85 时四条毫不相干的
    "Show HN: ..." 曾被并成一个事件。前缀是版式噪声，不是内容。
    """
    return _HN_PREFIX_RE.sub("", title).strip()


def publisher_domain(url: str) -> str:
    """从文章 URL 提取原发域名，用于统计"谁真正写了这篇"。

    HN 这类聚合源只提供入口，文章可能来自 nytimes.com。统计来源数时按
    域名去重，才能区分"两家媒体报道"和"同一篇报道被两个渠道转发"。
    主机名小写、去掉 www. 和末尾点；解析失败返回空字符串，不抛异常。
    """
    try:
        host = urlsplit((url or "").strip()).hostname or ""
    except ValueError:
        return ""
    host = host.lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return host[:255]


def is_community_post(title: str, url: str, source_slug: str) -> bool:
    """判断一条 HN 内容是不是社区讨论，而不是新闻报道。

    Show HN / Ask HN / Tell HN 是社区帖；没有外链的 item?id= 讨论页也是。
    它们保留在 Article 里供追溯，但不参与时间线和"全球事件"统计。
    """
    if source_slug != "hackernews":
        return False
    if _HN_PREFIX_RE.match(title or ""):
        return True
    return publisher_domain(url) == "news.ycombinator.com"


def normalize_url(url: str) -> str:
    """把同一个页面的各种写法收敛成同一个字符串。

    - 协议统一成 https（http 与 https 视为同一篇文章）
    - 主机名小写、去掉 www.
    - 去掉末尾斜杠与 #fragment
    - 去掉跟踪参数，其余参数排序
    """
    parts = urlsplit(url.strip())
    host = parts.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parts.path.rstrip("/") or "/"
    query = sorted(
        (key, value)
        for key, value in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _TRACKING_PARAMS
    )
    return urlunsplit(("https", host, path, urlencode(query), ""))


def title_tokens(title: str) -> frozenset[str]:
    """标题 -> token 集合。中文按字二元组，其他按空白切词。"""
    text = unicodedata.normalize("NFKC", title).lower()
    text = _SEPARATORS.sub(" ", text)
    tokens: set[str] = set()
    for chunk in text.split():
        if _CJK.search(chunk):
            if len(chunk) == 1:
                tokens.add(chunk)
            else:
                tokens.update(chunk[i : i + 2] for i in range(len(chunk) - 1))
        elif len(chunk) > 1:
            tokens.add(chunk)
    return frozenset(tokens)


def jaccard(left: frozenset[str], right: frozenset[str]) -> float:
    """两个 token 集合的交并比，范围 0~1。"""
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)
