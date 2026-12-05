"""数据源注册表。

加一个新来源 = 在本目录新建一个模块，实现 SLUG/DISPLAY_NAME/KIND/
HOMEPAGE/FEED_URL/WEIGHT 和 fetch()，然后在 ADAPTERS 里加一行。
别的代码一行都不用动——这就是留给「以后接入更多信息种类」的扩展点。
"""

from . import arxiv, hackernews, openai, qbitai, techcrunch, theverge
from .base import RawItem

ADAPTERS = {
    arxiv.SLUG: arxiv,
    hackernews.SLUG: hackernews,
    openai.SLUG: openai,
    qbitai.SLUG: qbitai,
    techcrunch.SLUG: techcrunch,
    theverge.SLUG: theverge,
}

__all__ = ["ADAPTERS", "RawItem"]
