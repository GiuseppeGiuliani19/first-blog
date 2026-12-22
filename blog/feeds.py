from django.contrib.syndication.views import Feed
from django.urls import reverse_lazy
from django.utils.text import Truncator

from .models import Post


class LatestPosts(Feed):
    title = 'My Blog'
    link = reverse_lazy('post_list')
    description = 'Gli ultimi post pubblicati'

    def items(self):
        return Post.objects.filter(published_date__isnull=False).select_related('author').order_by('-published_date')[:20]

    def item_description(self, post):
        return Truncator(post.text).words(60)

    def item_pubdate(self, post):
        return post.published_date

    def item_author_name(self, post):
        return post.author.username
