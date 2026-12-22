import hashlib

from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone

from .utils import sendTransaction


class Post(models.Model):
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=200)
    text = models.TextField()
    created_date = models.DateTimeField(default=timezone.now)
    published_date = models.DateTimeField(blank=True, null=True)
    liked = models.ManyToManyField(User,
    default=None, blank=True, related_name='liked')
    hash = models.CharField(max_length=66, default=None, null=True)
    TxId = models.CharField(max_length=66, default=None, null=True)


    @property
    def num_likes(self):
        return self.liked.all().count()

    def writeOnchain(self):
        digest = hashlib.sha256(self.text.encode('utf-8')).hexdigest()
        tx = sendTransaction(digest)
        # La rete può metterci molto: se nel frattempo il testo è cambiato o il post non c'è più, non si tocca nulla
        Post.objects.filter(pk=self.pk, text=self.text).update(TxId=tx, hash=digest)

    def publish(self):
        self.published_date = timezone.now()
        self.save()

    def get_absolute_url(self):
        return reverse('post_detail', args=[self.pk])

    def __str__(self):
        return self.title

LIKE_CHOICES = (
    ('Like', 'like'),
    ('Unlike', 'unlike'),
)
class Like(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    post = models.ForeignKey(Post, on_delete=models.CASCADE)
    value = models.CharField(choices=LIKE_CHOICES, default='Like', max_length=10)

    def __str__(self):
        return str(self.post)


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name='comments')
    author = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.TextField(max_length=1000)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_date', 'pk']

    def __str__(self):
        return f'{self.author}: {self.text[:40]}'


class FailedLogin(models.Model):
    """Accessi falliti degli ultimi 30 giorni. La password provata non si salva mai."""
    ip = models.CharField('indirizzo', max_length=45)
    username = models.CharField('nome utente', max_length=150)
    created_at = models.DateTimeField('quando', default=timezone.now, db_index=True)

    class Meta:
        indexes = [models.Index(fields=['ip', 'created_at']), models.Index(fields=['username', 'created_at'])]


class AccessAlert(models.Model):
    """Più di 5 tentativi falliti di fila."""
    ip = models.CharField('indirizzo', max_length=45)
    username = models.CharField('nome utente', max_length=150)
    created_at = models.DateTimeField('quando', default=timezone.now)
    seen = models.BooleanField('visto dal titolare', default=False)

    class Meta:
        ordering = ('-created_at', '-pk')
        verbose_name, verbose_name_plural = 'avviso di accesso', 'avvisi di accesso'

    def __str__(self):
        return f'{self.username} da {self.ip}'


class Attempt(models.Model):
    """Invii recenti per limitare gli abusi. L'indirizzo è salvato solo cifrato e si toglie alla scadenza."""
    key = models.CharField(max_length=64)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        indexes = [models.Index(fields=['key', 'expires_at'])]
