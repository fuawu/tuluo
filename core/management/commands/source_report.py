from django.core.management.base import BaseCommand
from django.db.models import Count

from core.models import Article, Source
from ingest.pipeline import source_interval_minutes


class Command(BaseCommand):
    help = "打印来源结构：文章数、占比、语言、每日上限、抓取间隔与健康度"

    def handle(self, *args, **options):
        total = Article.objects.count()
        sources = list(
            Source.objects.annotate(article_count=Count("articles")).order_by(
                "-article_count", "slug"
            )
        )

        self.stdout.write(
            "slug\tlang\tkind\tarticles\tshare\tdaily_limit\tinterval_min\t"
            "last_status\tlast_fetched_at"
        )
        for source in sources:
            share = source.article_count / total if total else 0
            try:
                interval = source_interval_minutes(source.slug)
            except KeyError:
                interval = "-"
            self.stdout.write(
                f"{source.slug}\t{source.lang}\t{source.kind}\t"
                f"{source.article_count}\t{share:.1%}\t{source.daily_limit}\t"
                f"{interval}\t{source.last_status or '-'}\t"
                f"{source.last_fetched_at or '-'}"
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
        self.stdout.write("按语言：")
        lang_rows = list(
            Article.objects.values("lang").annotate(n=Count("id")).order_by("-n")
        )
        for row in lang_rows:
            share = row["n"] / total if total else 0
            self.stdout.write(f"{row['lang']}\t{row['n']}\t{share:.1%}")

        self.stdout.write("")
        self.stdout.write("健康状态：")
        status_counts = {
            (row["last_status"] or "never"): row["n"]
            for row in Source.objects.values("last_status").annotate(n=Count("id"))
        }
        for status in ("ok", "failed", "capped", "never"):
            self.stdout.write(f"{status}\t{status_counts.get(status, 0)}")

        warnings = []
        if sources and total and sources[0].article_count / total > 0.5:
            share = sources[0].article_count / total
            warnings.append(f"单源占比过高：{sources[0].slug} 占 {share:.1%}")
        zh_count = next((row["n"] for row in lang_rows if row["lang"] == "zh"), 0)
        if total and zh_count / total < 0.1:
            warnings.append(f"中文占比偏低：{zh_count / total:.1%}")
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
        self.stdout.write(f"文章总数：{total}")
