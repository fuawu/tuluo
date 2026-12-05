"""里程碑判定。

规则 v1，两段式：

1. 当天判定（自动）：当日 salience 排名靠前的事件，且标题含"状态改变"类动词
   （发布 / 开源 / 首次 / 打破...）→ 标成候选里程碑。
2. 七天后追认（自动）：候选事件如果首发 24 小时之后还有新报道跟进 → 确认；
   如果没人再提 → 降回普通事件。

为什么不是一次判定？当天热度会骗人。隔了几天还有人写，才配放在时间线上。
为什么用排名而不是绝对分数？salience 的量纲随来源数量变化，排名才稳定。
"""

import math
from datetime import UTC, date, datetime, time, timedelta

from django.utils import timezone

from .models import Event, MilestoneState

DAILY_TOP_RATIO = 0.01
# 数据量小时 1% 会算成 0 条，所以给个下限。数据量上来后 1% 自然超过它。
MIN_PER_DAY = 3
# 首发 24 小时之后仍有报道 = "这件事没凉"，才算有跟进。
FOLLOW_UP_AFTER_HOURS = 24
CONFIRM_AFTER_DAYS = 7

_ZH_WORDS = ("发布", "开源", "首次", "推出", "上线", "突破", "打破", "宣布", "正式")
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
)


def has_event_word(title: str) -> bool:
    """标题里有没有表示"状态改变"的词。

    只是必要条件，不是充分条件——"发布会推迟"也含"发布"，所以它必须和
    重要度排名一起用，单独用会选出一堆噪音。
    """
    lowered = title.lower()
    if any(word in title for word in _ZH_WORDS):
        return True
    return any(word in lowered for word in _EN_WORDS)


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
        .order_by("-salience", "-first_seen_at")
    )
    if not events:
        return []

    quota = max(MIN_PER_DAY, math.ceil(len(events) * ratio))
    picked: list[Event] = []
    for event in events[:quota]:
        if not has_event_word(event.title):
            continue
        if event.milestone_state != MilestoneState.CANDIDATE:
            event.milestone_state = MilestoneState.CANDIDATE
            event.save(update_fields=["milestone_state"])
        picked.append(event)
    return picked


def _has_follow_up(event: Event) -> bool:
    """首发 24 小时之后，还有没有"新来源"报道这件事。

    只要求"还有文章"是不够的：同一家媒体隔天再发一篇自己的后续，也满足
    "还有文章"，但那不叫外部印证。这里要求的是"24 小时内没出现过的来源"
    才算出新报道——这正是设计文档里说的"7 天后仍有新来源"。

    代价：只有一个数据源时，永远不会有"新来源"，所以单源回放确认数为 0。
    这不是 bug，是规则想说的话：一家媒体的热度证明不了事情的重要性。
    """
    later = event.first_seen_at + timedelta(hours=FOLLOW_UP_AFTER_HOURS)
    early_sources = set(
        event.articles.filter(published_at__lte=later).values_list("source_id", flat=True)
    )
    return (
        event.articles.filter(published_at__gt=later)
        .exclude(source_id__in=early_sources)
        .exists()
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
        target = MilestoneState.CONFIRMED if _has_follow_up(event) else MilestoneState.NONE
        event.milestone_state = target
        event.save(update_fields=["milestone_state"])
        (confirmed if target == MilestoneState.CONFIRMED else demoted).append(event)
    return confirmed, demoted
