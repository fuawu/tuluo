from datetime import timedelta
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Prefetch, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import recommend
from .forms import SignupForm
from .models import (
    Article,
    Bookmark,
    Event,
    EventView,
    MilestoneState,
    Source,
    Topic,
    UserInterest,
)
from .topics import KIND_LABELS

# 首页一次取多少条。刻意不用 Paginator：OFFSET 分页在分片下会退化成
# "每个分片各取 N 条再归并"，翻到越深越慢。要翻页时改成游标分页
# （WHERE first_seen_at < 上一页最后一条）。
HOME_LIMIT = 20
# 首页推荐每页 12 条；完整列表最多来自 CANDIDATE_LIMIT 个候选事件，分页在
# Python 里做，不把 OFFSET 推到数据库。
HOME_RECOMMEND_PAGE_SIZE = 12

# 收藏列表一次最多返回多少条。
LIST_LIMIT = 50
# 搜索结果用页码分页，每页 20 条。当前事件量小，页码深度浅；将来分片时
# 按 ADR 0012 改成 first_seen_at + id 的游标分页。
SEARCH_PAGE_SIZE = 20

# 今日简报：过去 24 小时、最多列 10 条，其中前 3 条作为重点解读。
BRIEFING_HOURS = 24
BRIEFING_LEAD_LIMIT = 3
BRIEFING_LIMIT = 10
# 简报窗口按北京时间展示；查询和存储仍然用 UTC。
BRIEFING_TZ = ZoneInfo("Asia/Shanghai")


def _with_counts(queryset):
    """给事件列表加计数，只算新闻报道，不算 Show HN / Ask HN 社区帖。

    source_count 现在表示"不同原发域名数"，不是不同 Source 行数：HN 和
    TechCrunch 都转同一篇 nytimes.com 报道时，只能算一个来源。
    """
    news = Q(articles__is_community=False)
    return (
        queryset.select_related("category")
        .annotate(
            article_count=Count("articles", filter=news, distinct=True),
            community_count=Count(
                "articles", filter=Q(articles__is_community=True), distinct=True
            ),
            source_count=Count(
                "articles__publisher_domain",
                filter=news & ~Q(articles__publisher_domain=""),
                distinct=True,
            ),
        )
        .filter(Q(article_count__gt=0) | Q(community_count=0))
    )


def _with_event_cards(queryset):
    """列表页统一预取标签和非社区文章，供 _brief_event.html 使用。"""
    return queryset.prefetch_related(
        "topics",
        Prefetch(
            "articles",
            queryset=Article.objects.filter(is_community=False)
            .select_related("source")
            .order_by("-published_at"),
            to_attr="briefing_articles",
        ),
    )


def _attach_event_articles(events):
    """只给选出来的事件挂原文链接，避免首页一次预取 200 个事件的全部报道。"""
    events = list(events)
    ids = {event.pk for event in events}
    grouped = {}
    if ids:
        articles = (
            Article.objects.filter(event_id__in=ids, is_community=False)
            .select_related("source")
            .order_by("-published_at")
        )
        for article in articles:
            grouped.setdefault(article.event_id, []).append(article)
    for event in events:
        event.briefing_articles = grouped.get(event.pk, [])


def home(request):
    """首页：没登录看最新；登录后看"为你推荐 + 可能感兴趣 + 换换脑子"。

    "为你推荐"从最近 CANDIDATE_LIMIT 个事件里排序，完整列表在 Python 里分页，
    不把 OFFSET 推到数据库；主栏只放当前页，侧栏放推断兴趣和随机内容。
    """
    base = list(
        _with_counts(Event.objects.all())
        .prefetch_related("topics")
        .order_by("-first_seen_at")[: recommend.CANDIDATE_LIMIT]
    )
    if request.user.is_authenticated:
        context = recommend.build_home(base, request.user)
        ranked = context.pop("recommended_all", context["recommended"])
        page_obj = Paginator(ranked, HOME_RECOMMEND_PAGE_SIZE).get_page(
            request.GET.get("page")
        )
        recommended = list(page_obj.object_list)
        context.update(
            {
                "recommended": recommended,
                "page_obj": page_obj,
                "rank_start": page_obj.start_index() - 1 if recommended else 0,
                "personalized": True,
            }
        )
        cards = recommended + context["possible"] + context["bubble"]
        if not recommended:
            cards += context["latest"]
        _attach_event_articles(cards)
        return render(request, "core/home.html", context)
    events = base[:HOME_LIMIT]
    _attach_event_articles(events)
    return render(
        request,
        "core/home.html",
        {"events": events, "personalized": False},
    )


def briefing(request):
    """今日简报：过去 24 小时的事件概览和按重要度排序的阅读列表。

    只算至少有一篇新闻的事件；社区帖不进简报。排序用现成的 salience
    （来源权重 + 独立原发域名），不额外生成“为什么值得关注”的编辑判断。
    窗口按北京时间展示，数据仍按 UTC 查询和存储。
    """
    now = timezone.now()
    since = now - timedelta(hours=BRIEFING_HOURS)
    base = _with_counts(
        Event.objects.filter(first_seen_at__gte=since, first_seen_at__lte=now)
    ).filter(article_count__gt=0)
    total = base.count()
    events = list(
        _with_event_cards(base).order_by("-salience", "-first_seen_at")[:BRIEFING_LIMIT]
    )

    local_start = since.astimezone(BRIEFING_TZ)
    local_end = now.astimezone(BRIEFING_TZ)
    active_sources = Source.objects.filter(active=True).count()
    healthy_sources = (
        Source.objects.filter(active=True).exclude(last_status="failed").count()
    )
    failed_sources = Source.objects.filter(active=True, last_status="failed").count()

    return render(
        request,
        "core/briefing.html",
        {
            "events": events,
            "lead_events": events[:BRIEFING_LEAD_LIMIT],
            "more_events": events[BRIEFING_LEAD_LIMIT:],
            "lead_count": min(len(events), BRIEFING_LEAD_LIMIT),
            "shown_count": len(events),
            "has_more": total > len(events),
            "total": total,
            "active_sources": active_sources,
            "healthy_sources": healthy_sources,
            "failed_sources": failed_sources,
            "window_label": (
                f"{local_start:%m-%d %H:%M} – {local_end:%m-%d %H:%M}（北京时间）"
            ),
            "briefing_date": (
                f"{local_end.year}年{local_end.month}月{local_end.day}日"
            ),
        },
    )


def timeline(request):
    """时间线：只列已确认的里程碑，按时间正序——这是一条可以回溯的线。

    支持 ?topic=slug 与 ?period=YYYY-MM。两者都在数据库里过滤，不把全部
    里程碑取回来之后再在 Python 里筛。时间不单独做标签：first_seen_at
    已经是字段，月份只是它的一个筛选视图。
    """
    base = Event.objects.filter(milestone_state=MilestoneState.CONFIRMED)
    visible = base.filter(articles__is_community=False).distinct()
    periods = list(visible.dates("first_seen_at", "month", order="DESC"))
    milestones = _with_event_cards(_with_counts(base))
    topics = (
        Topic.objects.filter(
            events__milestone_state=MilestoneState.CONFIRMED,
            events__articles__is_community=False,
        )
        .distinct()
        .order_by("kind", "name")
    )
    slug = request.GET.get("topic", "").strip()
    current_topic = None
    if slug:
        current_topic = get_object_or_404(Topic, slug=slug)
        milestones = milestones.filter(topics=current_topic)

    period = request.GET.get("period", "").strip()
    current_period = None
    if len(period) == 7 and period[4] == "-":
        try:
            year, month = (int(part) for part in period.split("-", 1))
        except ValueError:
            pass
        else:
            if 1 <= month <= 12:
                current_period = period
                milestones = milestones.filter(
                    first_seen_at__year=year, first_seen_at__month=month
                )
    return render(
        request,
        "core/timeline.html",
        {
            "milestones": milestones.order_by("first_seen_at"),
            "topics": topics,
            "current_topic": current_topic,
            "periods": periods,
            "current_period": current_period,
        },
    )


def event_detail(request, event_id):
    """事件详情：标题 + 摘要 + 所有相关报道（原文链接，不转载全文）。

    登录用户每打开一次就记一笔浏览，这是"点击推断兴趣"的原料。
    """
    event = get_object_or_404(
        Event.objects.select_related("category").prefetch_related("topics"), pk=event_id
    )
    all_articles = list(
        event.articles.select_related("source").order_by("-published_at")
    )
    articles = [article for article in all_articles if not article.is_community]
    community_articles = [article for article in all_articles if article.is_community]
    source_count = len(
        {
            article.publisher_domain or f"source:{article.source_id}"
            for article in articles
        }
    )

    bookmarked = False
    if request.user.is_authenticated:
        view, created = EventView.objects.get_or_create(user=request.user, event=event)
        if not created:
            EventView.objects.filter(pk=view.pk).update(
                view_count=F("view_count") + 1, last_seen_at=timezone.now()
            )
        bookmarked = Bookmark.objects.filter(user=request.user, event=event).exists()

    return render(
        request,
        "core/event_detail.html",
        {
            "event": event,
            "articles": articles,
            "community_articles": community_articles,
            "source_count": source_count,
            "bookmarked": bookmarked,
        },
    )


def search(request):
    """按标题和摘要搜事件。只搜标题/摘要，不搜文章正文。

    中文用 icontains 子串匹配；英文在 MySQL 的 utf8mb4_unicode_ci 下大小写
    不敏感。量大了再换全文索引，这一版不 pretend 它是搜索引擎。
    """
    query = request.GET.get("q", "").strip()[:100]
    results = []
    total = 0
    page_obj = None
    page_range = []
    rank_start = 0
    if query:
        matches = _with_event_cards(
            _with_counts(
                Event.objects.filter(
                    Q(title__icontains=query) | Q(summary__icontains=query)
                )
            )
        ).order_by("-first_seen_at", "-id")
        total = matches.count()
        paginator = Paginator(matches, SEARCH_PAGE_SIZE)
        page_obj = paginator.get_page(request.GET.get("page"))
        results = list(page_obj.object_list)
        rank_start = page_obj.start_index() - 1 if results else 0
        if paginator.num_pages > 1:
            page_range = [
                {"number": number, "ellipsis": number == Paginator.ELLIPSIS}
                for number in paginator.get_elided_page_range(
                    page_obj.number, on_each_side=1, on_ends=1
                )
            ]
    return render(
        request,
        "core/search.html",
        {
            "query": query,
            "results": results,
            "total": total,
            "shown": len(results),
            "page_obj": page_obj,
            "page_range": page_range,
            "rank_start": rank_start,
            "page_size": SEARCH_PAGE_SIZE,
        },
    )


@login_required
def bookmarks(request):
    """我的收藏。只查当前用户，分片键就是 user_id。"""
    events = _with_event_cards(
        _with_counts(Event.objects.filter(bookmarks__user=request.user))
    ).order_by("-bookmarks__created_at")[:LIST_LIMIT]
    return render(request, "core/bookmarks.html", {"events": events})


@login_required
@require_POST
def toggle_bookmark(request, event_id):
    """收藏 / 取消收藏。只接受 POST，避免爬虫或预取把收藏点乱。"""
    event = get_object_or_404(Event, pk=event_id)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, event=event)
    if created:
        messages.success(request, "已收藏。")
    else:
        bookmark.delete()
        messages.success(request, "已取消收藏。")

    # 只允许跳回本站页面，防止 ?next=https://evil.example 被拿来做开放重定向。
    target = request.POST.get("next", "")
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return redirect(target)
    return redirect("core:event_detail", event_id=event.pk)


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
    topics = list(Topic.objects.order_by("kind", "slug"))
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
    groups = [
        (label, [topic for topic in topics if topic.kind == kind])
        for kind, label in KIND_LABELS
    ]
    groups = [(label, items) for label, items in groups if items]
    return render(
        request,
        "core/interests.html",
        {"topics": topics, "groups": groups, "selected": selected},
    )
