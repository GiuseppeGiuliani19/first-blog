from django.contrib import admin
from .models import Comment, Like, Post

class PostAdmin(admin.ModelAdmin):
    list_display = ["__str__", "published_date"]
    list_filter = ["published_date", "author"]
    search_fields = ["title", "text"]

    class Meta:
        model = Post



admin.site.register(Post, PostAdmin)
admin.site.register(Like)


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ["author", "post", "created_date"]
    search_fields = ["text"]
