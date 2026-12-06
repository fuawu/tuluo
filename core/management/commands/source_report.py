from django.core.management.base import BaseCommand
from django.db.models import Count

from core.models import Article, Source


class Command(BaseCommand):
    help = "打印来源结构：每个来源的文章数、占比、语言、每日上限与健康度"

    def handle(self, *args, **options):
        total = Article.objects.count()
        sources = Source.objects.annotate(article_count=Count("articles")).order_by(
            "-article_count", "slug"
        )

        self.stdout.write(
            "slug\tlang\tkind\tarticles\tshare\tdaily_limit\tlast_status\tlast_fetched_at"
        )
        for source in sources:
            share = source.article_count / total if total else 0
            self.stdout.write(
                f"{source.slug}\t{source.lang}\t{source.kind}\t{source.article_count}\t"
                f"{share:.1%}\t{source.daily_limit}\t{source.last_status or '-'}\t"
                f"{source.last_fetched_at or '-'}"
            )

        self.stdout.write("")
        self.stdout.write("按语言：")
        for row in Article.objects.values("lang").annotate(n=Count("id")).order_by("-n"):
            share = row["n"] / total if total else 0
            self.stdout.write(f"{row['lang']}\t{row['n']}\t{share:.1%}")

        self.stdout.write("")
        self.stdout.write(f"文章总数：{total}")
