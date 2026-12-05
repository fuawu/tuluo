"""把还没归属事件的文章聚成事件。

用法：
    uv run python manage.py cluster_events
    uv run python manage.py cluster_events --threshold 0.5
    uv run python manage.py cluster_events --method jaccard   # 强制用基线
    uv run python manage.py cluster_events --rebuild     # 清空重算，仅开发环境用
"""

from django.core.management import call_command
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
            "--method",
            choices=["auto", "jaccard", "embedding"],
            default=clustering.DEFAULT_METHOD,
            help="聚类方法；auto = 装得上向量模型就用向量（默认 %(default)s）",
        )
        parser.add_argument(
            "--threshold",
            type=float,
            default=None,
            help="相似度阈值 0~1；不填则按方法取默认（Jaccard 0.45 / embedding 0.72）",
        )
        parser.add_argument(
            "--linkage",
            choices=list(clustering.LINKAGES),
            default=clustering.DEFAULT_LINKAGE,
            help="和事件比相似度时比质心还是最近的成员（默认 %(default)s）",
        )
        parser.add_argument(
            "--rebuild",
            action="store_true",
            help="清空所有聚类结果后全量重算。Event 是派生数据，重建不会丢文章。",
        )

    def handle(self, *args, **options):
        method = clustering.resolve_method(options["method"])
        merged = 0
        if options["rebuild"]:
            created, attached, merged = clustering.rebuild(
                threshold=options["threshold"],
                method=method,
                linkage=options["linkage"],
            )
        else:
            created, attached = clustering.cluster_articles(
                window_hours=options["window"],
                threshold=options["threshold"],
                method=method,
                linkage=options["linkage"],
            )
        total = created + attached
        self.stdout.write(
            f"[event:{method}] 处理 {total} 篇，新建 {created} 个事件，归并 {attached} 篇"
        )
        if merged:
            self.stdout.write(f"  二次合并：{merged} 个事件合进了别的簇")
        call_command("classify_topics", verbosity=0)
        self.stdout.write("[topic] 已按当前规则重算主题标签")
