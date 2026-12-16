from debug_toolbar.toolbar import debug_toolbar_urls
from django.conf import settings
from django.urls import path

from apps.admin.views import AdminView, ArticleView, UserListView
from apps.user.views import (
    UserInfoView,
    UserLoginView,
    UserLogoutView,
    UserRegisterView,
    healthy,
    home,
)

urlpatterns = [
    path('healthy/', healthy, name='healthy'),
    path('', home, name='home'),
    # User
    path('register/', UserRegisterView.as_view(), name='register'),
    path('login/', UserLoginView.as_view(), name='login'),
    path('logout/', UserLogoutView.as_view(), name='logout'),
    path('user-info/', UserInfoView.as_view(), name='user-info'),
    # Admin
    path('admin/', AdminView.as_view(), name='admin'),
    path('admin/users/', UserListView.as_view(), name='admin-user-list'),
    path('write_article/', ArticleView.as_view(), name='write_article'),
]

if settings.DEBUG is True:
    urlpatterns += debug_toolbar_urls()
