"""用历史数据回放整条流水线，把过去 N 天的里程碑补出来。

    uv run python manage.py backfill --days 30

它做三件事：
1. 按天抓取历史区间（目前只有 hackernews 支持，它的 API 能按时间过滤）；
2. 聚成事件；
3. 逐日重放里程碑规则：先标当天的候选，再按"当天"的视角复核 7 天前的候选。

为什么必须逐日重放，不能一次批量判定？因为规则本身是"当时只能看到当时
的数据"。一次性拿全部数据算，等于让第一天的判定偷看了后面 30 天发生的事，
这叫前视偏差（lookahead bias），评估出来的数字不可信。

诚实声明：这仍然是回放，不是真实运行。真实运行里"新来源出现的时间"是
不可预知的，回放里我们把它当已知。写报告要写清楚这一点。
"""

from datetime import UTC, datetime, time, timedelta

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from core import milestones
from core.clustering import cluster_articles
from core.models import Event, MilestoneState
from ingest.pipeline import ingest_items
from ingest.sources import ADAPTERS


class RangeAdapter:
    """只做静态检查用的协议注释，真正的实现见 ingest/sources/。"""


class Command(BaseCommand):
    help = "回放过去 N 天的数据：抓取 → 聚类 → 逐日重放里程碑规则"

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="回放多少天")
        parser.add_argument("--source", default="hackernews", help="支持时间区间的来源 slug")
        parser.add_argument("--per-day", type=int, default=80, help="每天最多抓多少条")
        parser.add_argument("--skip-fetch", action="store_true", help="只用库里已有数据重放")
        parser.add_argument(
            "--method",
            choices=["auto", "jaccard", "embedding"],
            default="auto",
            help="聚类方法；对比实验时分别指定 jaccard / embedding（默认 auto）",
        )

    def handle(self, *args, **options):
        slug = options["source"]
        if slug not in ADAPTERS:
            self.stderr.write(f"未知来源：{slug}")
            return
        adapter = ADAPTERS[slug]
        if not options["skip_fetch"] and not hasattr(adapter, "fetch_range"):
            self.stderr.write(f"[{slug}] 不支持时间区间抓取，无法回填")
            return

        today = timezone.now().date()
        start_day = today - timedelta(days=options["days"])

        if not options["skip_fetch"]:
            self._fetch_history(adapter, slug, start_day, today, options["per_day"])

        created, attached = cluster_articles(method=options["method"])
        self.stdout.write(
            f"[event:{options['method']}] 新建 {created} 个事件，归并 {attached} 篇"
        )
        call_command("classify_topics", verbosity=0)
        self.stdout.write("[topic] 已按当前规则重算主题标签")

        # 回放必须从干净状态开始，否则上次留下的 confirmed 会挡住这次重判
        Event.objects.update(milestone_state=MilestoneState.NONE)
        self.stdout.write("[replay] 已清空旧的里程碑状态，从头重判")

        confirmed_total = picked_total = 0
        day = start_day
        while day <= today:
            picked = milestones.mark_candidates(day=day)
            # 这一天结束时能看到的全部信息：复核 7 天前的候选
            end_of_day = datetime.combine(day, time.max, tzinfo=UTC)
            confirmed, demoted = milestones.confirm_old(as_of=end_of_day)
            picked_total += len(picked)
            confirmed_total += len(confirmed)
            if picked or confirmed:
                self.stdout.write(
                    f"[{day}] 候选 {len(picked)} / 确认 {len(confirmed)} / 降级 {len(demoted)}"
                )
                for event in confirmed:
                    self.stdout.write(f"  + {event.title[:70]}")
            day += timedelta(days=1)

        self.stdout.write(
            f"[replay] {start_day} ~ {today} 共标候选 {picked_total} 个，"
            f"确认里程碑 {confirmed_total} 个"
        )

    def _fetch_history(self, adapter, slug, start_day, today, per_day):
        day = start_day
        total_created = total_existing = 0
        while day <= today:
            start = datetime.combine(day, time.min, tzinfo=UTC)
            end = start + timedelta(days=1)
            try:
                items = adapter.fetch_range(start, end, limit=per_day)
                created, existing = ingest_items(slug, items)
            except Exception as exc:  # 某一天挂了不该拖垮整个回填
                self.stderr.write(f"[{day}] 抓取失败：{exc}")
                day += timedelta(days=1)
                continue
            total_created += created
            total_existing += existing
            self.stdout.write(f"[{day}] 新增 {created} 条，已存在 {existing} 条")
            day += timedelta(days=1)
        self.stdout.write(
            f"[fetch] 共新增 {total_created} 条，跳过已存在 {total_existing} 条"
        )
