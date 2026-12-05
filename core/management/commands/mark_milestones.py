"""每日跑一次：标出当天的里程碑候选，并复核 7 天前的候选。

    uv run python manage.py mark_milestones
    uv run python manage.py mark_milestones --day 2026-12-05
    uv run python manage.py mark_milestones --as-of 2026-12-20T00:00:00+00:00  # 补算追认
"""

from datetime import date, datetime

from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from core import milestones


class Command(BaseCommand):
    help = "标记里程碑候选，并复核满 7 天的候选"

    def add_arguments(self, parser):
        parser.add_argument("--day", help="只判定这一天（YYYY-MM-DD），默认今天（UTC）")
        parser.add_argument(
            "--ratio",
            type=float,
            default=milestones.DAILY_TOP_RATIO,
            help="当天取前百分之几（默认 %(default)s）",
        )
        parser.add_argument("--as-of", help="追认的时间基准，ISO8601，默认现在")
        parser.add_argument(
            "--skip-confirm",
            action="store_true",
            help="只标候选，不复核 7 天前的候选",
        )

    def handle(self, *args, **options):
        day = self._parse_day(options.get("day"))
        picked = milestones.mark_candidates(day=day, ratio=options["ratio"])
        self.stdout.write(f"[milestone] {day} 标记候选 {len(picked)} 个")
        for event in picked:
            self.stdout.write(f"  - {event.title[:60]}  (重要度 {event.salience:.2f})")

        if options["skip_confirm"]:
            return
        as_of = self._parse_as_of(options.get("as_of"))
        confirmed, demoted = milestones.confirm_old(as_of=as_of)
        self.stdout.write(f"[milestone] 追认 {len(confirmed)} 个，降级 {len(demoted)} 个")
        for event in confirmed:
            self.stdout.write(f"  + {event.title[:60]}")

    @staticmethod
    def _parse_day(raw: str | None) -> date:
        if not raw:
            return timezone.now().date()
        parsed = parse_date(raw)
        if parsed is None:
            raise ValueError(f"日期格式应为 YYYY-MM-DD，收到 {raw}")
        return parsed

    @staticmethod
    def _parse_as_of(raw: str | None) -> datetime | None:
        if not raw:
            return None
        parsed = parse_datetime(raw)
        if parsed is None:
            raise ValueError(f"时间格式应为 ISO8601，收到 {raw}")
        return parsed
