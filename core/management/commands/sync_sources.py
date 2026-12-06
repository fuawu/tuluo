from django.core.management.base import BaseCommand

from core.models import Source
from ingest.sources import SOURCE_META


class Command(BaseCommand):
    help = "把 meta.py 的语言与每日上限同步到已有的 Source 行"

    def handle(self, *args, **options):
        updated = 0
        for slug, meta in SOURCE_META.items():
            updated += Source.objects.filter(slug=slug).update(
                lang=str(meta["lang"]),
                daily_limit=int(meta["daily_limit"]),
            )
        self.stdout.write(f"已同步 {updated} 个来源的语言与每日上限")
