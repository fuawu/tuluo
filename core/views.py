from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db.models import Count, F
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from . import recommend
from .forms import SignupForm
from .models import Event, EventView, MilestoneState, Topic, UserInterest

# 首页一次取多少条。刻意不用 Paginator：OFFSET 分页在分片下会退化成
# "每个分片各取 N 条再归并"，翻到越深越慢。要翻页时改成游标分页
# （WHERE first_seen_at < 上一页最后一条）。
HOME_LIMIT = 20


def _with_counts(queryset):
    return queryset.select_related("category").annotate(
        article_count=Count("articles", distinct=True),
        source_count=Count("articles__source", distinct=True),
    )


def home(request):
    """首页：没登录看最新；登录后看"为你推荐 + 可能感兴趣 + 换换脑子"。"""
    base = list(
        _with_counts(Event.objects.all())
        .prefetch_related("topics")
        .order_by("-first_seen_at")[: recommend.CANDIDATE_LIMIT]
    )
    if request.user.is_authenticated:
        context = recommend.build_home(base, request.user)
        context["personalized"] = True
        return render(request, "core/home.html", context)
    return render(
        request,
        "core/home.html",
        {"events": base[:HOME_LIMIT], "personalized": False},
    )


def timeline(request):
    """时间线：只列已确认的里程碑，按时间正序——这是一条可以回溯的线。"""
    milestones = _with_counts(
        Event.objects.filter(milestone_state=MilestoneState.CONFIRMED)
    ).order_by("first_seen_at")
    return render(request, "core/timeline.html", {"milestones": milestones})


def event_detail(request, event_id):
    """事件详情：标题 + 摘要 + 所有相关报道（原文链接，不转载全文）。

    登录用户每打开一次就记一笔浏览，这是"点击推断兴趣"的原料。
    """
    event = get_object_or_404(
        Event.objects.select_related("category").prefetch_related("topics"), pk=event_id
    )
    articles = list(event.articles.select_related("source").order_by("-published_at"))
    source_count = len({article.source_id for article in articles})

    if request.user.is_authenticated:
        view, created = EventView.objects.get_or_create(user=request.user, event=event)
        if not created:
            EventView.objects.filter(pk=view.pk).update(
                view_count=F("view_count") + 1, last_seen_at=timezone.now()
            )

    return render(
        request,
        "core/event_detail.html",
        {"event": event, "articles": articles, "source_count": source_count},
    )


def signup(request):
    """注册后直接登录，并把人送到兴趣选择页。"""
    if request.user.is_authenticated:
        return redirect("core:home")
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "账号建好了，先选几个你关心的方向。")
        return redirect("core:interests")
    return render(request, "core/signup.html", {"form": form})


@login_required
def interests(request):
    """兴趣选择：整批替换，不做逐条增删——表单一次提交就是一次完整状态。"""
    topics = list(Topic.objects.order_by("slug"))
    if request.method == "POST":
        known = {topic.slug for topic in topics}
        selected = set(request.POST.getlist("topics")) & known
        UserInterest.objects.filter(user=request.user).delete()
        UserInterest.objects.bulk_create(
            [
                UserInterest(user=request.user, topic=topic)
                for topic in topics
                if topic.slug in selected
            ]
        )
        messages.success(request, f"已保存 {len(selected)} 个兴趣。")
        return redirect("core:home")

    selected = set(
        UserInterest.objects.filter(user=request.user).values_list("topic__slug", flat=True)
    )
    return render(request, "core/interests.html", {"topics": topics, "selected": selected})
