"""删除没有命中任何标签的事件。

只删 Event，不删 Article：Article.event 是 SET_NULL，原始文章会保留，
以后规则改进或重新聚类还能再生成事件。默认只预览，加 --apply 才真正删除。

用法：
    uv run python manage.py purge_untagged_events
    uv run python manage.py purge_untagged_events --apply
"""

from django.core.management.base import BaseCommand
from django.db.models import Count

from core.models import Article, Event


class Command(BaseCommand):
    help = "删除没有命中任何标签的事件（保留原始文章）"

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="真正删除；不加这个参数只打印候选数量",
        )

    def handle(self, *args, **options):
        events = (
            Event.objects.annotate(tag_count=Count("topic_links"))
            .filter(tag_count=0)
            .order_by("id")
        )
        total = events.count()
        articles = Article.objects.filter(event__in=events).count()

        if not options["apply"]:
            self.stdout.write(
                f"[purge] 预览：{total} 个无标签事件，关联 {articles} 篇文章；"
                "文章会保留，事件不删。加 --apply 执行。"
            )
            for event in events[:5]:
                self.stdout.write(f"  - {event.pk} {event.title[:80]}")
            return

        if not total:
            self.stdout.write("[purge] 没有无标签事件，无需删除。")
            return

        event_ids = list(events.values_list("id", flat=True))
        article_ids = list(
            Article.objects.filter(event_id__in=event_ids).values_list("id", flat=True)
        )
        self.stdout.write(f"[purge] 删除 {total} 个无标签事件，保留 {articles} 篇文章")
        deleted, _ = Event.objects.filter(id__in=event_ids).delete()
        # 文章保留，但打上跳过标记，避免下一次 cluster_events 又把它们聚成事件。
        Article.objects.filter(id__in=article_ids).update(cluster_skip=True)
        self.stdout.write(
            f"[purge] 完成，删除对象数（含关联行）{deleted}，"
            f"跳过聚类文章 {len(article_ids)} 篇"
        )
