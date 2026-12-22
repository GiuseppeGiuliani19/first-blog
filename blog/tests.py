import os
import subprocess
import sys
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import User
from django.core import mail
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from . import accessi
from .models import AccessAlert, Comment, FailedLogin, Like, Post
from .security import blocked, record


class BlogTests(TestCase):
    def setUp(self):
        self.a = User.objects.create_user('a', password='pw-Test-12345')
        self.b = User.objects.create_user('b', password='pw-Test-12345')
        self.post = Post.objects.create(author=self.a, title='Ciao', text='primo post',
                                        published_date=timezone.now())
        self.draft = Post.objects.create(author=self.a, title='Bozza', text='segreta')

    def test_drafts_are_private(self):
        self.assertNotContains(self.client.get('/'), 'Bozza')
        self.assertEqual(self.client.get(f'/post/{self.draft.pk}/').status_code, 404)
        self.client.force_login(self.b)
        self.assertEqual(self.client.get(f'/post/{self.draft.pk}/').status_code, 404)
        for url in ('/drafts/', '/search?q=segreta', '/list_specific_user', '/feed/', '/posts'):
            self.assertNotContains(self.client.get(url), 'Bozza', msg_prefix=url)

    def test_authors_page_hides_other_accounts(self):
        User.objects.create_user('silenzioso')
        self.client.force_login(self.b)
        page = self.client.get('/list_specific_user')
        self.assertContains(page, '<td>a</td><td>1</td>', html=False)  # la bozza non si conta
        self.assertNotContains(page, 'silenzioso')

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
        self.assertEqual(self.client.post(f'/post/{self.draft.pk}/', {'text': 'x'}).status_code, 404)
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

    def test_feed_survives_control_characters(self):
        Post.objects.create(author=self.a, title='Strano\x08titolo', text='testo\x0bstrano', published_date=timezone.now())
        self.assertContains(self.client.get('/feed/'), 'Stranotitolo')

    def test_new_posts_are_limited(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client.force_login(self.b)
        for n in range(21):
            page = self.client.post('/post/new/', {'title': f'Post {n}', 'text': 'x'})
        self.assertContains(page, 'Troppi post')
        self.assertEqual(Post.objects.filter(author=self.b).count(), 20)

    def test_post_text_has_a_maximum_length(self):
        self.client.force_login(self.a)
        too_long, longest = 'x' * 20_001, 'x' * 20_000
        for url in ('/post/new/', f'/post/{self.draft.pk}/edit/'):
            self.assertContains(self.client.post(url, {'title': 'Lungo', 'text': too_long}), '20000')
        self.assertFalse(Post.objects.filter(title='Lungo').exists())
        self.client.post('/post/new/', {'title': 'Lungo', 'text': longest})
        self.assertEqual(Post.objects.get(title='Lungo').text, longest)

    def test_posts_json_has_only_the_latest(self):
        Post.objects.bulk_create(Post(author=self.a, title=f'Numero {n}', text='x', published_date=timezone.now()) for n in range(25))
        page = self.client.get('/posts')
        self.assertEqual(len(page.json()), 20)
        self.assertContains(page, 'Numero 24')
        self.assertNotContains(page, 'primo post')

    def test_sending_to_the_chain_keeps_later_changes(self):
        gone = Post.objects.create(author=self.a, title='Via', text='x', published_date=timezone.now())

        def slow_network(digest):  # mentre la rete risponde, l'autore corregge un post ed elimina l'altro
            Post.objects.filter(pk=self.post.pk).update(text='corretto')
            Post.objects.filter(pk=gone.pk).delete()
            return '0x' + '1' * 64

        with patch('blog.models.sendTransaction', slow_network):
            self.post.writeOnchain()
            gone.writeOnchain()
        self.post.refresh_from_db()
        self.assertEqual((self.post.text, self.post.TxId), ('corretto', None))
        self.assertFalse(Post.objects.filter(pk=gone.pk).exists())
        with patch('blog.models.sendTransaction', return_value='0x' + '2' * 64):
            self.post.writeOnchain()
        self.post.refresh_from_db()
        self.assertEqual((self.post.TxId, len(self.post.hash)), ('0x' + '2' * 64, 64))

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
        for n in range(5):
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

    def wrong_login(self, times, username='capo', ip='203.0.113.9'):
        for _ in range(times):
            self.client.post('/login/', {'username': username, 'password': 'PasswordProvata!'}, REMOTE_ADDR=ip)

    def test_alert_only_after_more_than_five_attempts(self):
        with self.assertNoLogs('accessi', 'WARNING'):
            self.wrong_login(5)
        self.assertFalse(AccessAlert.objects.exists())
        with self.assertLogs('accessi', 'WARNING') as log:
            self.wrong_login(1)
        self.assertIn('203.0.113.9', log.output[0])
        with self.assertNoLogs('accessi', 'WARNING'):
            self.wrong_login(80)  # un solo avviso, e il database non si riempie
        self.assertEqual((AccessAlert.objects.count(), FailedLogin.objects.count()), (1, 50))
        page = self.client.post('/login/', {'username': 'capo', 'password': 'pw-Test-12345'}, follow=True)
        self.assertContains(page, 'Attenzione: più di 5 tentativi')
        self.client.post('/logout/')
        page = self.client.post('/login/', {'username': 'capo', 'password': 'pw-Test-12345'}, follow=True)
        self.assertNotContains(page, 'Attenzione: più di 5 tentativi')

    def test_typed_names_stay_out_of_the_log(self):
        with self.assertLogs('accessi', 'WARNING') as log:
            self.wrong_login(6, username='PasswordScrittaQui!')
        self.assertIn('203.0.113.9', log.output[0])
        self.assertNotIn('PasswordScrittaQui!', ''.join(log.output))

    def test_guessing_usernames_is_limited(self):
        data = {'username': 'capo', 'email': 'x@example.com', 'password1': 'a', 'password2': 'b'}
        for _ in range(20):
            self.assertContains(self.client.post('/register/', data), 'già presente')
        page = self.client.post('/register/', data)
        self.assertContains(page, 'Troppe registrazioni')
        self.assertNotContains(page, 'già presente')

    def test_limits_are_shared_between_processes(self):
        request = RequestFactory().get('/')
        for _ in range(3):
            record(request, 'prova', 600)
        cache.clear()  # un altro processo non vede la memoria di questo
        self.assertTrue(blocked(request, 'prova', 3))
        self.assertFalse(blocked(request, 'altra', 3))

    def test_one_ipv6_network_counts_as_one_address(self):
        for n in range(1, 6):  # sempre la stessa connessione, ogni volta con un indirizzo diverso
            self.wrong_login(1, ip=f'2001:db8:0:1::{n}')
        good = {'username': 'capo', 'password': 'pw-Test-12345'}
        for ip, status in (('2001:db8:0:1:aaaa::9', 200), ('2001:db8:0:2::1', 302)):
            self.assertEqual(self.client.post('/login/', good, REMOTE_ADDR=ip).status_code, status, ip)

    def test_address_used_for_the_limits(self):
        for ip, counted in (('203.0.113.5', '203.0.113.5'), ('::ffff:203.0.113.5', '203.0.113.5'),
                            ('2001:db8:0:1:2:3:4:5', '2001:db8:0:1::/64'), ('non-un-indirizzo', 'non-un-indirizzo'), ('', '')):
            self.assertEqual(accessi.client_ip(RequestFactory().get('/', REMOTE_ADDR=ip)), counted)

    def test_many_addresses_against_one_account_raise_the_alert(self):
        with self.assertLogs('accessi', 'WARNING'):
            for n in range(6):
                self.wrong_login(1, ip=f'198.51.100.{n}')
        self.assertEqual(AccessAlert.objects.get().username, 'capo')

    @override_settings(EMAIL_HOST='posta.example.com', ALERT_EMAIL='gestore@example.com')
    def test_alert_is_sent_by_email(self):
        User.objects.filter(username='capo').update(email='titolare@example.com')
        with self.assertLogs('accessi', 'WARNING'):
            self.wrong_login(6)
        self.assertEqual(sorted(m.to[0] for m in mail.outbox), ['gestore@example.com', 'titolare@example.com'])
        with self.assertLogs('accessi', 'WARNING'), patch('blog.accessi.send_mail', side_effect=OSError):
            self.wrong_login(6, ip='192.0.2.1')  # la posta che non risponde non blocca il sito

    def test_passwords_are_stored_only_as_hashes(self):
        self.client.post('/register/', {'username': 'nuovo', 'email': 'n@example.com',
                                        'password1': 'Segreta-98765', 'password2': 'Segreta-98765'})
        self.wrong_login(1, username='nuovo')
        self.assertTrue(User.objects.get(username='nuovo').password.startswith('pbkdf2_sha256$'))
        dump = '\n'.join(connection.connection.iterdump())
        self.assertIn('nuovo', dump)
        for secret in ('Segreta-98765', 'PasswordProvata!', 'pw-Test-12345'):
            self.assertNotIn(secret, dump)

    def test_admin_exists_only_at_the_chosen_address(self):
        self.assertEqual(settings.ADMIN_PATH, 'admin')  # predefinito durante lo sviluppo
        code = ("import django, os; django.setup(); from django.test import Client; "
                "print(*[Client().get(p, secure=True).status_code for p in ('/admin/login/', '/x7k2-uffici/login/')])")
        env = {**os.environ, 'DJANGO_SETTINGS_MODULE': 'mysite.settings', 'DJANGO_DEBUG': '0', 'DJANGO_SECRET_KEY': 'x' * 60,
               'DJANGO_ALLOWED_HOSTS': 'testserver', 'ADMIN_PATH': ''}
        for path, expected in (('', '404 404'), ('/x7k2-uffici/', '404 200')):
            env['ADMIN_PATH'] = path
            done = subprocess.run([sys.executable, '-W', 'ignore', '-c', code], env=env, cwd=settings.BASE_DIR, capture_output=True, text=True)
            self.assertEqual(done.stdout.strip(), expected, done.stderr[-600:])

    def test_no_page_reveals_the_admin_address(self):
        for path in ('/password_reset/', '/password_reset/done/', '/reset/MQ/abc-def/', '/reset/done/'):
            self.assertEqual(self.client.get(path).status_code, 404, path)
        self.client.force_login(User.objects.get(username='capo'))
        page = self.client.get('/password_change/')
        self.assertContains(page, 'Cambia password')
        self.assertNotContains(page, 'href="/admin/')

    def change_password(self, old, new='Nuova-98765-pw'):
        return self.client.post('/password_change/', {'old_password': old, 'new_password1': new, 'new_password2': new}, follow=True)

    def test_change_password(self):
        self.client.force_login(User.objects.get(username='capo'))
        self.assertContains(self.change_password('pw-Test-12345'), 'Password cambiata')
        self.assertIn('_auth_user_id', self.client.session)
        self.assertTrue(User.objects.get(username='capo').check_password('Nuova-98765-pw'))

    def test_guessing_the_current_password_is_limited(self):
        self.client.force_login(User.objects.get(username='capo'))
        for _ in range(6):
            self.change_password('pw-Test-12345', new='123')  # nuova password troppo debole: non è un tentativo
        for _ in range(5):
            self.assertNotContains(self.change_password('sbagliata'), 'Troppi tentativi')
        self.assertContains(self.change_password('pw-Test-12345'), 'Troppi tentativi')
        self.assertTrue(User.objects.get(username='capo').check_password('pw-Test-12345'))

    def test_right_passwords_are_not_errors(self):
        for _ in range(12):
            self.client.logout()
            self.client.post('/login/', {'username': 'capo', 'password': 'pw-Test-12345'})
            self.assertIn('_auth_user_id', self.client.session)
        self.assertFalse(FailedLogin.objects.exists())
