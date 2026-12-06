"""里程碑判定。

规则 v2，两段式：

1. 当天判定（自动）：标题含"状态改变"类动词（发布 / 开源 / 首次 / 打破 /
   辞职 / 起诉 / 收购...），并且要么排进当天 salience 前列，要么已经有
   至少两个独立来源 → 标成候选里程碑。
2. 七天后追认（自动）：候选事件如果首发 24 小时之后还有新来源跟进，或者
   7 天内已经有两个独立来源互相印证 → 确认；如果没人再提 → 降回普通事件。

为什么不是一次判定？当天热度会骗人。隔了几天还有人写，才配放在时间线上。
为什么用排名而不是绝对分数？salience 的量纲随来源数量变化，排名才稳定。
"""

import math
import re
from datetime import UTC, date, datetime, time, timedelta

from django.db.models import Count, Q
from django.utils import timezone

from .models import Event, MilestoneState

DAILY_TOP_RATIO = 0.01
# 数据量小时 1% 会算成 0 条，所以给个下限。数据量上来后 1% 自然超过它。
MIN_PER_DAY = 3
# 首发 24 小时之后仍有报道 = "这件事没凉"，才算有跟进。
FOLLOW_UP_AFTER_HOURS = 24
CONFIRM_AFTER_DAYS = 7
# 两个独立来源互相印证，也算"这件事值得记住"。
MIN_SOURCES = 2

_ZH_WORDS = (
    "发布",
    "开源",
    "首次",
    "推出",
    "上线",
    "突破",
    "打破",
    "宣布",
    "正式",
    "辞职",
    "卸任",
    "起诉",
    "诉讼",
    "禁令",
    "封禁",
    "收购",
    "并购",
    "合并",
    "裁员",
    "罚款",
    "调查",
    "退市",
    "破产",
    "召回",
)
_EN_WORDS = (
    "launch",
    "release",
    "open source",
    "open-source",
    "unveil",
    "first",
    "breakthrough",
    "announce",
    "ships",
    "resign",
    "step down",
    "steps down",
    "sue",
    "suing",
    "lawsuit",
    "ban",
    "banning",
    "banned",
    "acquire",
    "acquisition",
    "merger",
    "layoff",
    "investigation",
    "ipo",
    "delist",
    "bankrupt",
    "recall",
    "reverses course",
    "returns as ceo",
)


def _matches_english(word: str, lowered: str) -> bool:
    """英文按词边界匹配，避免 ban 命中 bank、sue 命中 issue。"""
    pattern = r"\b" + re.escape(word) + r"(?:s|es|ed|d|ing)?\b"
    return re.search(pattern, lowered) is not None


def has_event_word(title: str) -> bool:
    """标题里有没有表示"状态改变"的词。

    只是必要条件，不是充分条件——"发布会推迟"也含"发布"，所以它必须和
    重要度排名一起用，单独用会选出一堆噪音。
    """
    if any(word in title for word in _ZH_WORDS):
        return True
    lowered = title.lower()
    return any(_matches_english(word, lowered) for word in _EN_WORDS)


def _day_bounds(day: date) -> tuple[datetime, datetime]:
    start = datetime.combine(day, time.min, tzinfo=UTC)
    return start, start + timedelta(days=1)


def daily_quota(total: int) -> int:
    """当天取几条进候选。"""
    if total <= 0:
        return 0
    return max(MIN_PER_DAY, math.ceil(total * DAILY_TOP_RATIO))


def mark_candidates(day: date | None = None, ratio: float = DAILY_TOP_RATIO) -> list[Event]:
    """把某一天里够格的事件标成候选里程碑，返回被标的列表。"""
    day = day or timezone.now().date()
    start, end = _day_bounds(day)
    events = list(
        Event.objects.filter(first_seen_at__gte=start, first_seen_at__lt=end)
        .exclude(milestone_state=MilestoneState.CONFIRMED)
        .annotate(
            source_count=Count(
                "articles__publisher_domain",
                filter=Q(articles__is_community=False)
                & ~Q(articles__publisher_domain=""),
                distinct=True,
            ),
            news_count=Count(
                "articles", filter=Q(articles__is_community=False), distinct=True
            ),
        )
        .filter(news_count__gt=0)
        .order_by("-salience", "-first_seen_at")
    )
    if not events:
        return []

    quota = max(MIN_PER_DAY, math.ceil(len(events) * ratio))
    picked: list[Event] = []
    for index, event in enumerate(events):
        if not has_event_word(event.title):
            continue
        # 两个独立来源可以突破当天配额，但标题仍要像"发生了结构性变化"，
        # 否则多来源的八卦/日常更新也会混进时间线。
        if index >= quota and event.source_count < MIN_SOURCES:
            continue
        if event.milestone_state != MilestoneState.CANDIDATE:
            event.milestone_state = MilestoneState.CANDIDATE
            event.save(update_fields=["milestone_state"])
        picked.append(event)
    return picked


def _has_follow_up(event: Event) -> bool:
    """首发 24 小时之后，还有没有"新来源"报道这件事。

    只要求"还有文章"是不够的：同一家媒体隔天再发一篇自己的后续，也满足
    "还有文章"，但那不叫外部印证。这里要求的是"24 小时内没出现过的原发
    域名"才算出新报道——这正是设计文档里说的"7 天后仍有新来源"。

    用域名而不是 source_id：HN 和 TechCrunch 都转同一篇 nytimes.com 报道，
    是同一篇原文被两个渠道转发，不是两家媒体独立跟进。社区帖不参与。

    代价：只有一个原发域名时，永远不会有"新来源"，所以单源回放确认数为 0。
    这不是 bug，是规则想说的话：一家媒体的热度证明不了事情的重要性。
    """
    later = event.first_seen_at + timedelta(hours=FOLLOW_UP_AFTER_HOURS)
    news = event.articles.filter(is_community=False).exclude(publisher_domain="")
    early_domains = set(
        news.filter(published_at__lte=later).values_list("publisher_domain", flat=True)
    )
    return news.filter(published_at__gt=later).exclude(
        publisher_domain__in=early_domains
    ).exists()


def _has_independent_sources(event: Event) -> bool:
    """7 天内是否已经有两个不同原发域名报道同一事件。

    _has_follow_up 要求"24 小时后才出现的新来源"，更严格；但很多真实事件
    在首发当天就被多家媒体同时报道，这种独立印证同样能证明不是单源噪音。
    同一篇原文被两个渠道转发只算一个域名；社区帖不参与。
    """
    cutoff = event.first_seen_at + timedelta(days=CONFIRM_AFTER_DAYS)
    return (
        event.articles.filter(is_community=False, published_at__lte=cutoff)
        .exclude(publisher_domain="")
        .values("publisher_domain")
        .distinct()
        .count()
        >= MIN_SOURCES
    )


def confirm_old(as_of: datetime | None = None) -> tuple[list[Event], list[Event]]:
    """复核满 7 天的候选，返回 (确认, 降级) 两个列表。"""
    as_of = as_of or timezone.now()
    cutoff = as_of - timedelta(days=CONFIRM_AFTER_DAYS)
    candidates = Event.objects.filter(
        milestone_state=MilestoneState.CANDIDATE, first_seen_at__lte=cutoff
    )

    confirmed: list[Event] = []
    demoted: list[Event] = []
    for event in candidates:
        target = (
            MilestoneState.CONFIRMED
            if _has_follow_up(event) or _has_independent_sources(event)
            else MilestoneState.NONE
        )
        event.milestone_state = target
        event.save(update_fields=["milestone_state"])
        (confirmed if target == MilestoneState.CONFIRMED else demoted).append(event)
    return confirmed, demoted
