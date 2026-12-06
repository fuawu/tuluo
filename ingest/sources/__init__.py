"""数据源注册表。

加一个新来源 = 在本目录新建一个模块，实现 SLUG/DISPLAY_NAME/KIND/
HOMEPAGE/FEED_URL/WEIGHT 和 fetch()，然后在 ADAPTERS 里加一行。
别的代码一行都不用动——这就是留给「以后接入更多信息种类」的扩展点。
"""

from . import (
    arxiv,
    constructiondive,
    hackernews,
    ieee,
    insideevs,
    mit_ai,
    mit_biological,
    mit_chemical,
    mit_engineering,
    mit_materials,
    mit_mechanical,
    openai,
    powermag,
    qbitai,
    sciencedaily,
    spacenews,
    techcrunch,
    theverge,
)
from .base import RawItem

ADAPTERS = {
    arxiv.SLUG: arxiv,
    constructiondive.SLUG: constructiondive,
    hackernews.SLUG: hackernews,
    ieee.SLUG: ieee,
    insideevs.SLUG: insideevs,
    mit_ai.SLUG: mit_ai,
    mit_biological.SLUG: mit_biological,
    mit_chemical.SLUG: mit_chemical,
    mit_engineering.SLUG: mit_engineering,
    mit_materials.SLUG: mit_materials,
    mit_mechanical.SLUG: mit_mechanical,
    openai.SLUG: openai,
    powermag.SLUG: powermag,
    qbitai.SLUG: qbitai,
    sciencedaily.SLUG: sciencedaily,
    spacenews.SLUG: spacenews,
    techcrunch.SLUG: techcrunch,
    theverge.SLUG: theverge,
}

__all__ = ["ADAPTERS", "RawItem"]
