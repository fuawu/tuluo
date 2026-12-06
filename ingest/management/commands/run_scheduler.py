"""常驻调度器：按来源间隔抓取，适合单独开一个进程。

Windows 上不想常驻时，用 --once 交给任务计划程序，每 30 分钟跑一次即可。
"""

import logging
import os

from apscheduler.schedulers.blocking import BlockingScheduler
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

logger = logging.getLogger(__name__)


def _default_interval() -> int:
    try:
        return max(1, int(os.getenv("FETCH_INTERVAL_MINUTES", "30")))
    except ValueError:
        return 30


class Command(BaseCommand):
    help = "按来源间隔定时抓取；--once 只跑一轮，方便系统计划任务调用"

    def add_arguments(self, parser):
        parser.add_argument(
            "--interval",
            type=int,
            default=_default_interval(),
            help="每隔多少分钟检查一次（默认 30，可用 FETCH_INTERVAL_MINUTES 覆盖）",
        )
        parser.add_argument("--source", default="all", help="来源 slug，或 all")
        parser.add_argument("--limit", type=int, default=30, help="每个来源最多取多少条")
        parser.add_argument(
            "--once",
            action="store_true",
            help="只跑一轮就退出；适合 Windows 任务计划程序",
        )

    def _run_cycle(self, source: str, limit: int) -> bool:
        close_old_connections()
        try:
            call_command(
                "fetch_news",
                source=source,
                limit=limit,
                due=True,
                stdout=self.stdout,
            )
            # 抓取和聚类之后顺手复核时间线：满 7 天的候选该确认就确认。
            call_command("mark_milestones", stdout=self.stdout)
        except Exception:
            logger.exception("定时抓取失败")
            return False
        finally:
            close_old_connections()
        return True

    def handle(self, *args, **options):
        source = options["source"]
        limit = options["limit"]

        if options["once"]:
            if not self._run_cycle(source, limit):
                raise CommandError("本轮抓取失败，请查看上面的日志")
            return

        scheduler = BlockingScheduler(timezone=settings.TIME_ZONE)
        scheduler.add_job(
            self._run_cycle,
            "interval",
            minutes=options["interval"],
            args=[source, limit],
            id="fetch-news",
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )
        self.stdout.write(
            f"[scheduler] 每 {options['interval']} 分钟检查一次到期来源；Ctrl+C 停止"
        )
        self._run_cycle(source, limit)
        try:
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            self.stdout.write("[scheduler] 已停止")
