"""模板里能读到的全局开关。

标签暂时从界面隐藏，但数据库和接口都保留；把 SHOW_TOPICS 设成 1 就全部回来。
"""

from django.conf import settings


def site_flags(request):
    return {"show_topics": settings.SHOW_TOPICS}
