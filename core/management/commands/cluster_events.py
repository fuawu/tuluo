"""把还没归属事件的文章聚成事件。

用法：
    uv run python manage.py cluster_events
    uv run python manage.py cluster_events --threshold 0.5
    uv run python manage.py cluster_events --rebuild     # 清空重算，仅开发环境用
"""

from django.core.management.base import BaseCommand

from core import clustering


class Command(BaseCommand):
    help = "把未归属的文章聚成事件（v0：标题 token 相似度 + 时间窗）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--window",
            type=int,
            default=clustering.DEFAULT_WINDOW_HOURS,
            help="时间窗，单位小时（默认 %(default)s）",
        )
        parser.add_argument(
            "--threshold",
            type=float,
            default=clustering.DEFAULT_THRESHOLD,
            help="Jaccard 阈值 0~1（默认 %(default)s）",
        )
        parser.add_argument(
            "--rebuild",
            action="store_true",
            help="清空所有聚类结果后全量重算。Event 是派生数据，重建不会丢文章。",
        )

    def handle(self, *args, **options):
        if options["rebuild"]:
            created, attached = clustering.rebuild(threshold=options["threshold"])
        else:
            created, attached = clustering.cluster_articles(
                window_hours=options["window"],
                threshold=options["threshold"],
            )
        total = created + attached
        self.stdout.write(
            f"[event] 处理 {total} 篇，新建 {created} 个事件，归并 {attached} 篇"
        )
