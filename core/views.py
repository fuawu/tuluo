from django.db.models import Count
from django.shortcuts import get_object_or_404, render

from .models import Event

# 首页一次取多少条。刻意不用 Paginator：OFFSET 分页在分片下会退化成
# "每个分片各取 N 条再归并"，翻到越深越慢。要翻页时改成游标分页
# （WHERE first_seen_at < 上一页最后一条）。
HOME_LIMIT = 20


def home(request):
    """首页：最近的事件，附带该事件被多少篇报道、多少个来源覆盖。"""
    events = (
        Event.objects.select_related("category")
        .annotate(
            article_count=Count("articles", distinct=True),
            source_count=Count("articles__source", distinct=True),
        )
        .order_by("-first_seen_at")[:HOME_LIMIT]
    )
    return render(request, "core/home.html", {"events": events})


def event_detail(request, event_id):
    """事件详情：标题 + 摘要 + 所有相关报道（原文链接，不转载全文）。"""
    event = get_object_or_404(Event.objects.select_related("category"), pk=event_id)
    articles = list(event.articles.select_related("source").order_by("-published_at"))
    source_count = len({article.source_id for article in articles})
    return render(
        request,
        "core/event_detail.html",
        {"event": event, "articles": articles, "source_count": source_count},
    )
