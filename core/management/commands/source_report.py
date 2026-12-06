from django.core.management.base import BaseCommand
from django.db.models import Count, Q

from core.models import Article, Event, Source
from ingest.pipeline import source_interval_minutes


class Command(BaseCommand):
    help = "打印来源结构：新闻/社区拆分、原发域名、语言、健康度与事件可见数"

    def handle(self, *args, **options):
        total = Article.objects.count()
        news_total = Article.objects.filter(is_community=False).count()
        community_total = total - news_total
        sources = list(
            Source.objects.annotate(
                article_count=Count("articles"),
                news_count=Count(
                    "articles",
                    filter=Q(articles__is_community=False),
                    distinct=True,
                ),
                community_count=Count(
                    "articles",
                    filter=Q(articles__is_community=True),
                    distinct=True,
                ),
            ).order_by("-article_count", "slug")
        )

        self.stdout.write(
            "slug\tlang\tkind\tarticles\tnews\tcommunity\tshare\t"
            "daily_limit\tinterval_min\tlast_status\tlast_fetched_at"
        )
        for source in sources:
            share = source.article_count / total if total else 0
            try:
                interval = source_interval_minutes(source.slug)
            except KeyError:
                interval = "-"
            self.stdout.write(
                f"{source.slug}\t{source.lang}\t{source.kind}\t"
                f"{source.article_count}\t{source.news_count}\t"
                f"{source.community_count}\t{share:.1%}\t"
                f"{source.daily_limit}\t{interval}\t"
                f"{source.last_status or '-'}\t{source.last_fetched_at or '-'}"
            )

        self.stdout.write("")
        self.stdout.write("按类型：")
        for row in (
            Source.objects.values("kind")
            .annotate(n=Count("id", distinct=True), articles=Count("articles"))
            .order_by("kind")
        ):
            self.stdout.write(
                f"{row['kind']}\t{row['n']} 个来源\t{row['articles']} 篇文章"
            )

        self.stdout.write("")
        self.stdout.write("按语言（只算新闻，不含社区帖）：")
        lang_rows = list(
            Article.objects.filter(is_community=False)
            .values("lang")
            .annotate(n=Count("id"))
            .order_by("-n")
        )
        for row in lang_rows:
            share = row["n"] / news_total if news_total else 0
            self.stdout.write(f"{row['lang']}\t{row['n']}\t{share:.1%}")

        self.stdout.write("")
        self.stdout.write("按原发域名（只算新闻，前 15）：")
        domain_rows = list(
            Article.objects.filter(is_community=False)
            .exclude(publisher_domain="")
            .values("publisher_domain")
            .annotate(
                articles=Count("id"),
                events=Count("event", distinct=True),
            )
            .order_by("-articles", "publisher_domain")[:15]
        )
        for row in domain_rows:
            share = row["articles"] / news_total if news_total else 0
            self.stdout.write(
                f"{row['publisher_domain']}\t{row['articles']}\t"
                f"{share:.1%}\t{row['events']} 个事件"
            )

        self.stdout.write("")
        self.stdout.write("健康状态：")
        status_counts = {
            (row["last_status"] or "never"): row["n"]
            for row in Source.objects.values("last_status").annotate(n=Count("id"))
        }
        for status in ("ok", "failed", "capped", "never"):
            self.stdout.write(f"{status}\t{status_counts.get(status, 0)}")

        events_total = Event.objects.count()
        events_visible = (
            Event.objects.filter(articles__is_community=False).distinct().count()
        )
        self.stdout.write("")
        self.stdout.write(
            f"事件：{events_total} 个总数，{events_visible} 个可见"
            f"（至少 1 篇新闻），{events_total - events_visible} 个只含社区帖"
        )

        warnings = []
        if sources and news_total and sources[0].news_count / news_total > 0.5:
            share = sources[0].news_count / news_total
            warnings.append(
                f"单渠道新闻占比过高：{sources[0].slug} 占 {share:.1%}"
            )
        zh_count = next((row["n"] for row in lang_rows if row["lang"] == "zh"), 0)
        if news_total and zh_count / news_total < 0.1:
            warnings.append(f"中文新闻占比偏低：{zh_count / news_total:.1%}")
        if status_counts.get("failed", 0):
            warnings.append(f"有 {status_counts['failed']} 个来源最近一次抓取失败")
        if status_counts.get("never", 0):
            warnings.append(
                f"有 {status_counts['never']} 个来源没有增量抓取记录（可能是历史回放）"
            )

        self.stdout.write("")
        self.stdout.write("告警：")
        if warnings:
            for warning in warnings:
                self.stdout.write(f"- {warning}")
        else:
            self.stdout.write("- 无")

        self.stdout.write("")
        self.stdout.write(
            f"文章总数：{total}（新闻 {news_total} / 社区 {community_total}）"
        )
