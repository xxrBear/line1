from django.shortcuts import render
from django.views import View

from apps.user.models import User


class UserListView(View):
    def get(self, request):
        users = User.objects.filter(is_active=True).values("id", "username")
        return render(request, 'admin/user_list.html', context={'users': users})


class AdminView(View):
    def get(self, request):
        return render(request, 'admin/admin.html')


class ArticleView(View):
    def get(self, request):
        return render(request, 'admin/write_article.html')
