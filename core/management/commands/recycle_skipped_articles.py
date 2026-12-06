"""把跳过的文章放回聚类，只保留能落到有标签事件上的部分。

这些文章原来属于“没有命中任何标签”的事件，事件被 purge 后文章打了
cluster_skip。直接全部放回会把同样的噪声重新聚出来，所以命令完整跑一遍
聚类和分类，再把仍然无标签的事件删掉、文章重新跳过。净效果是：
能挂到已有事件上的文章被回收，不能的回到池子里，不污染时间线。

默认 dry-run：在事务里完整执行后回滚，只打印会发生的数字。
加 --apply 才真正写库。

用法：
    uv run python manage.py recycle_skipped_articles
    uv run python manage.py recycle_skipped_articles --apply
    uv run python manage.py recycle_skipped_articles --source hackernews --limit 100
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models import Count

from core import clustering
from core.models import Article, Event


class Command(BaseCommand):
    help = "把 cluster_skip 文章重新聚类，保留有标签的结果（默认 dry-run）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply", action="store_true", help="真正写库；不加只打印预览"
        )
        parser.add_argument("--source", default="", help="只处理某个来源 slug")
        parser.add_argument(
            "--limit", type=int, default=0, help="最多处理多少篇（0 表示全部）"
        )
        parser.add_argument(
            "--method",
            choices=["auto", "jaccard", "embedding"],
            default="embedding",
            help="聚类方法（默认 embedding）",
        )

    def handle(self, *args, **options):
        articles = Article.objects.filter(cluster_skip=True, event__isnull=True)
        if options["source"]:
            articles = articles.filter(source__slug=options["source"])
        articles = articles.order_by("published_at", "id")
        if options["limit"]:
            articles = articles[: options["limit"]]
        article_ids = list(articles.values_list("id", flat=True))

        if not article_ids:
            self.stdout.write("[recycle] 没有可回收的文章")
            return

        self.stdout.write(
            f"[recycle] 候选 {len(article_ids)} 篇，方法 {options['method']}"
        )
        if options["apply"]:
            stats = self._run(article_ids, options["method"])
            self.stdout.write(self._format(stats))
            return

        with transaction.atomic():
            stats = self._run(article_ids, options["method"])
            transaction.set_rollback(True)
        self.stdout.write(self._format(stats))
        self.stdout.write("[recycle] dry-run 已回滚；加 --apply 才会真正写库")

    def _run(self, article_ids: list[int], method: str) -> dict[str, int]:
        reset = Article.objects.filter(id__in=article_ids).update(cluster_skip=False)
        created, attached = clustering.cluster_articles(method=method)
        call_command("classify_topics", verbosity=0)

        touched = Event.objects.filter(articles__id__in=article_ids).distinct()
        untagged = (
            touched.annotate(tag_count=Count("topic_links"))
            .filter(tag_count=0)
            .order_by("id")
        )
        untagged_ids = list(untagged.values_list("id", flat=True))
        dropped_articles = list(
            Article.objects.filter(event_id__in=untagged_ids).values_list("id", flat=True)
        )
        Event.objects.filter(id__in=untagged_ids).delete()
        if dropped_articles:
            Article.objects.filter(id__in=dropped_articles).update(cluster_skip=True)

        kept = Event.objects.filter(articles__id__in=article_ids).distinct()
        recovered = Article.objects.filter(
            id__in=article_ids, event__isnull=False
        ).count()
        return {
            "reset": reset,
            "created": created,
            "attached": attached,
            "untagged_events": len(untagged_ids),
            "reskipped": len(dropped_articles),
            "kept_events": kept.count(),
            "recovered": recovered,
            "tagged_events": kept.annotate(tag_count=Count("topic_links"))
            .filter(tag_count__gt=0)
            .count(),
        }

    def _format(self, stats: dict[str, int]) -> str:
        return (
            f"[recycle] 放回 {stats['reset']} 篇，聚类新建 {stats['created']} 个事件、"
            f"归并 {stats['attached']} 篇；删除无标签事件 {stats['untagged_events']} 个，"
            f"重新跳过 {stats['reskipped']} 篇；"
            f"保留 {stats['kept_events']} 个事件（其中有标签 {stats['tagged_events']} 个），"
            f"回收文章 {stats['recovered']} 篇"
        )
