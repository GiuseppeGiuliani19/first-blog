from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError
from django.test import TestCase
from django.utils import timezone

from .models import Comment, Like, Post


class BlogTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user('a', password='pw-Test-12345')
        self.b = User.objects.create_user('b', password='pw-Test-12345')
        self.post = Post.objects.create(author=self.a, title='Ciao', text='primo post',
                                        published_date=timezone.now())
        self.draft = Post.objects.create(author=self.a, title='Bozza', text='segreta')

    def test_drafts_are_private(self):
        self.assertNotContains(self.client.get('/'), 'Bozza')
        self.assertEqual(self.client.get(f'/post/{self.draft.pk}/').status_code, 403)

    def test_only_author_changes_posts(self):
        for url in (f'/post/{self.post.pk}/remove/', f'/post/{self.draft.pk}/publish/'):
            self.assertEqual(self.client.post(url).status_code, 302)
        self.client.login(username='b', password='pw-Test-12345')
        for action in ('remove', 'edit'):
            self.assertEqual(self.client.post(f'/post/{self.post.pk}/{action}/').status_code, 403)
        self.assertEqual(Post.objects.count(), 2)

    def test_hack_word_rejected(self):
        self.client.login(username='a', password='pw-Test-12345')
        self.client.post('/post/new/', {'title': 'x', 'text': 'HACK'})
        self.assertEqual(Post.objects.count(), 2)

    def test_like_toggle(self):
        self.client.login(username='b', password='pw-Test-12345')
        for expected in (1, 0):
            self.client.post('/', {'post_id': self.post.pk})
            self.assertEqual(self.post.num_likes, expected)

    def test_pages(self):
        self.client.login(username='a', password='pw-Test-12345')
        for url in ('/', '/search?q=primo', '/posts', '/tutorial', '/ip', '/id', '/string',
                    '/list_specific_user', '/writeOnchain', '/drafts/', '/post/new/',
                    f'/post/{self.post.pk}/', f'/post/{self.post.pk}/edit/', '/register/', '/login/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_comments(self):
        url = f'/post/{self.post.pk}/'
        self.assertEqual(self.client.post(url, {'text': 'ciao'}).status_code, 302)
        self.assertEqual(Comment.objects.count(), 0)
        self.client.login(username='b', password='pw-Test-12345')
        self.client.post(url, {'text': '<script>x</script>'})
        self.assertContains(self.client.get(url), '&lt;script&gt;')
        self.assertContains(self.client.post(url, {'text': ' '}), 'errorlist')
        self.assertEqual(self.client.post(f'/post/{self.draft.pk}/', {'text': 'x'}).status_code, 403)
        mine = Comment.objects.create(post=self.post, author=self.a, text='mio')
        self.assertEqual(self.client.post(f'/comment/{mine.pk}/remove/').status_code, 403)
        self.client.login(username='a', password='pw-Test-12345')
        for comment in Comment.objects.all():  # l'autore del post può eliminare anche quelli degli altri
            self.assertEqual(self.client.post(f'/comment/{comment.pk}/remove/').status_code, 302)
        self.assertEqual(Comment.objects.count(), 0)

    def test_pagination_and_search_pages(self):
        for i in range(12):
            Post.objects.create(author=self.a, title=f'Numero {i}', text='serie', published_date=timezone.now())
        self.assertContains(self.client.get('/'), 'Pagina 1 di 2')
        self.assertContains(self.client.get('/?page=2'), 'Ciao')
        self.assertContains(self.client.get('/search?q=serie'), 'q=serie&amp;page=2')
        self.assertEqual(self.client.get('/?page=boh').status_code, 200)

    def test_feed_has_no_drafts(self):
        page = self.client.get('/feed/')
        self.assertContains(page, 'Ciao')
        self.assertNotContains(page, 'Bozza')

    def test_like_returns_to_the_same_page_but_not_outside(self):
        self.client.login(username='b', password='pw-Test-12345')
        url = f'/post/{self.post.pk}/'
        self.assertRedirects(self.client.post('/', {'post_id': self.post.pk, 'next': url}), url)
        self.assertRedirects(self.client.post('/', {'post_id': self.post.pk, 'next': 'https://evil.example/'}), '/')

class OddInputTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('lettore', password='pw-Test-12345')
        self.post = Post.objects.create(author=self.user, title='Titolo', text='Testo', published_date=timezone.now())
        self.client.force_login(self.user)

    def test_strange_post_id(self):
        for value in ('²', '٣', '-1', '9' * 40, 'abc', ''):
            self.assertEqual(self.client.post('/', {'post_id': value}).status_code, 404, value)

    def test_duplicated_like_rows(self):
        for _ in range(2):
            Like.objects.create(user=self.user, post=self.post)
        self.assertEqual(self.client.post('/', {'post_id': self.post.pk}).status_code, 302)
        self.assertEqual(self.post.num_likes, 1)

    def test_publishing_twice_keeps_the_date(self):
        before = self.post.published_date
        self.client.post(f'/post/{self.post.pk}/publish/')
        self.post.refresh_from_db()
        self.assertEqual(self.post.published_date, before)


class SecurityTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        User.objects.create_superuser('capo', password='pw-Test-12345')

    def test_wrong_passwords_block_every_login_page(self):
        for n in range(10):
            self.client.post('/login/' if n % 2 else '/admin/login/', {'username': 'capo', 'password': 'no'})
        good = {'username': 'capo', 'password': 'pw-Test-12345'}
        self.assertContains(self.client.post('/login/', good), 'Troppi tentativi')
        self.client.post('/admin/login/', good)
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertEqual(self.client.post('/login/', good, REMOTE_ADDR='203.0.113.5').status_code, 302)

    def test_registrations_are_limited(self):
        for n in range(12):
            self.client.post('/register/', {'username': f'utente{n}', 'email': f'u{n}@example.com',
                                            'password1': 'pw-Test-12345', 'password2': 'pw-Test-12345'})
        self.assertEqual(User.objects.count(), 11)

    def test_same_username_at_the_same_time(self):
        data = {'username': 'stesso', 'email': 'a@example.com', 'password1': 'pw-Test-12345', 'password2': 'pw-Test-12345'}
        with patch('blog.views.RegisterForm.save', side_effect=IntegrityError):
            self.assertContains(self.client.post('/register/', data), 'già in uso')

    def test_headers(self):
        self.assertIn("default-src 'self'", self.client.get('/')['Content-Security-Policy'])
