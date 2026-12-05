from django.shortcuts import render

from .models import Event


def home(request):
    """首页：按首次出现时间倒序的事件流。

    这里刻意用切片而不是 Django 的 Paginator：Paginator 靠 OFFSET，
    第 9 周上了分片之后 OFFSET 会变成「每个分片各取 N+M 条再归并」，
    数据一多就崩。分页第一版就该用游标，见 docs/contract.md。
    """
    events = Event.objects.select_related("category").order_by("-first_seen_at")[:20]
    return render(request, "core/home.html", {"events": events})
