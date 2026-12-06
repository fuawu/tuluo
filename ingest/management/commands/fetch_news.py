from django.core.management import call_command
from django.core.management.base import BaseCommand

from core.clustering import cluster_articles
from ingest.pipeline import ingest, mark_source
from ingest.sources import ADAPTERS


class Command(BaseCommand):
    help = "从数据源抓取条目并入库（幂等，可以反复跑）"

    def add_arguments(self, parser):
        parser.add_argument("--source", default="all", help="来源 slug，或 all")
        parser.add_argument("--limit", type=int, default=30, help="每个来源最多取多少条")
        parser.add_argument(
            "--no-cluster",
            action="store_true",
            help="抓完不自动聚成事件（默认会聚）",
        )
        parser.add_argument(
            "--method",
            choices=["auto", "jaccard", "embedding"],
            default="auto",
            help="聚类方法，auto = 有向量模型就走向量（默认）",
        )

    def handle(self, *args, **options):
        slugs = list(ADAPTERS) if options["source"] == "all" else [options["source"]]

        for slug in slugs:
            if slug not in ADAPTERS:
                self.stderr.write(f"未知来源：{slug}")
                continue
            try:
                created, existing = ingest(slug, limit=options["limit"])
            except Exception as exc:  # 一个源挂了不该拖垮整批
                mark_source(slug, "failed", str(exc))
                self.stderr.write(f"[{slug}] 抓取失败：{exc}")
                continue
            self.stdout.write(f"[{slug}] 新增 {created} 条，已存在 {existing} 条")

        if options["no_cluster"]:
            return
        created, attached = cluster_articles(method=options["method"])
        self.stdout.write(
            f"[event:{options['method']}] 新建 {created} 个事件，归并 {attached} 篇"
        )
        call_command("classify_topics", verbosity=0)
        self.stdout.write("[topic] 已按当前规则重算主题标签")
