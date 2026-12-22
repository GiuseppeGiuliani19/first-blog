from django.contrib import admin
from .models import AccessAlert, Comment, Like, Post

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


@admin.register(AccessAlert)
class AccessAlertAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'username', 'ip', 'seen')
    search_fields = ('username', 'ip')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
