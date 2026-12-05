"""数据源注册表。

加一个新来源 = 在本目录新建一个模块，实现 SLUG/DISPLAY_NAME/KIND/
HOMEPAGE/FEED_URL/WEIGHT 和 fetch()，然后在 ADAPTERS 里加一行。
别的代码一行都不用动——这就是留给「以后接入更多信息种类」的扩展点。
"""

from . import hackernews, qbitai
from .base import RawItem

ADAPTERS = {
    hackernews.SLUG: hackernews,
    qbitai.SLUG: qbitai,
}

__all__ = ["ADAPTERS", "RawItem"]
