from django.urls import path

from . import views
from .feeds import LatestPosts

urlpatterns = [
    path('', views.post_list, name='post_list'),
    path('search', views.search, name='search'),
    path('post/<int:pk>/', views.post_detail, name='post_detail'),
    path('post/new/', views.post_new, name='post_new'),
    path('post/<int:pk>/edit/', views.post_edit, name='post_edit'),
    path('drafts/', views.post_draft_list, name='post_draft_list'),
    path('post/<int:pk>/publish/', views.post_publish, name='post_publish'),
    path('post/<int:pk>/remove/', views.post_remove, name='post_remove'),
    path('comment/<int:pk>/remove/', views.comment_remove, name='comment_remove'),
    path('feed/', LatestPosts(), name='feed'),
    path('register/', views.register, name='register'),
    path('ip', views.ip, name='ip_data'),
    path('id', views.id_utente, name='id_utente'),
    path('writeOnchain', views.writeOnchain, name='write_onchain'),
    path('posts', views.posts, name='posts_json'),
    path('string', views.string, name='string'),
    path('list_specific_user', views.list_specific_user, name='list_specific_user'),
    path('tutorial', views.tutorial, name='tutorial'),
]
