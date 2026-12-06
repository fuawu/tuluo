"""手动运行跨语言保守桥；不放进每日抓取。"""

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from core import cross_language
from core.models import Article


class Command(BaseCommand):
    help = "把同一事件的中英文文章用 E5 + 共享实体做保守合并（手动运行，不增量）"

    def add_arguments(self, parser):
        parser.add_argument("--threshold", type=float, default=cross_language.DEFAULT_THRESHOLD)
        parser.add_argument("--window-days", type=int, default=cross_language.DEFAULT_WINDOW_DAYS)
        parser.add_argument("--dry-run", action="store_true", help="只打印候选对，不写库")
        parser.add_argument("--skip-classify", action="store_true", help="合并后不重跑标签")

    def handle(self, *args, **options):
        if not cross_language.available():
            raise CommandError(cross_language.reason_unavailable() or "跨语言模型不可用")
        articles = list(
            Article.objects.exclude(event=None)
            .only("id", "title", "lang", "published_at", "event_id")
            .order_by("published_at", "id")
        )
        pairs = cross_language.find_bridge_pairs(
            articles,
            threshold=options["threshold"],
            window_days=options["window_days"],
        )
        for pair in pairs:
            self.stdout.write(f"{pair.score:.4f}  {pair.zh.title[:70]}  ||  {pair.en.title[:70]}")
        if options["dry_run"]:
            self.stdout.write(f"阈值 {options['threshold']:.2f}：{len(pairs)} 对（dry-run）")
            return
        groups, merged = cross_language.merge_bridge_pairs(pairs)
        self.stdout.write(
            f"阈值 {options['threshold']:.2f}：{len(pairs)} 对，{groups} 组，合并 {merged} 个事件"
        )
        if merged and not options["skip_classify"]:
            call_command("classify_topics")
