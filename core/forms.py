"""表单。

Django 自带的 UserCreationForm 默认绑在 auth.User 上。项目换了
AUTH_USER_MODEL 之后必须显式指定 Meta.model，否则注册时会报
"Manager isn't available; 'auth.User' has been swapped"。
"""

from django.contrib.auth.forms import UserCreationForm

from .models import User


class SignupForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username",)
