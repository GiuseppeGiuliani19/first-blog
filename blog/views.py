import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .forms import CommentForm, PostForm, RegisterForm
from .models import Comment, Like, Post
from .security import blocked, record, staff_only
from .utils import ChainError


def published():
    return (Post.objects.filter(published_date__isnull=False)
            .select_related('author').prefetch_related('liked', 'comments').order_by('-published_date', '-pk'))


def page_of(request, queryset):
    return Paginator(queryset, 10).get_page(request.GET.get('page'))


def own_post(request, pk):
    post = get_object_or_404(Post, pk=pk)
    if post.author != request.user and not request.user.is_staff:
        raise PermissionDenied
    return post


def post_list(request):
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        post_id = request.POST.get('post_id', '')
        post = get_object_or_404(published(), pk=post_id if post_id.isascii() and post_id.isdigit() else 0)
        # Due clic simultanei possono aver creato due righe: ne basta una, senza errori
        like = Like.objects.filter(user=request.user, post=post).first() or Like(user=request.user, post=post)
        if post.liked.filter(pk=request.user.pk).exists():
            post.liked.remove(request.user)
            like.value = 'Unlike'
        else:
            post.liked.add(request.user)
            like.value = 'Like'
        like.save()
        # Torna alla pagina in cui si trovava il lettore
        back = request.POST.get('next', '')
        if url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}):
            return redirect(back)
        return redirect('post_list')
    return render(request, 'blog/post_list.html', {'posts': page_of(request, published())})


def search(request):
    query = (request.GET.get('q') or request.POST.get('searched') or '').strip()
    results = published().filter(Q(title__icontains=query) | Q(text__icontains=query)) if query else Post.objects.none()
    return render(request, 'blog/search.html', {'searched': query, 'posts': page_of(request, results)})


def post_detail(request, pk):
    post = get_object_or_404(Post, pk=pk)
    owner = post.author == request.user or request.user.is_staff
    if not post.published_date and not owner:
        raise Http404  # non si dice nemmeno che la bozza esiste
    form = CommentForm(request.POST or None)
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect('login')
        if not post.published_date:
            raise PermissionDenied
        if blocked(request, 'comment', 20):
            form.add_error(None, 'Troppi commenti in poco tempo: riprova tra qualche minuto.')
        elif form.is_valid():
            record(request, 'comment', 10 * 60)
            comment = form.save(commit=False)
            comment.post, comment.author = post, request.user
            comment.save()
            return redirect(f'{post.get_absolute_url()}#commento-{comment.pk}')
    return render(request, 'blog/post_detail.html', {
        'post': post, 'owner': owner, 'form': form, 'comments': post.comments.select_related('author')})


@login_required
@require_POST
def comment_remove(request, pk):
    """Può eliminarlo chi l'ha scritto, l'autore del post o un amministratore."""
    comment = get_object_or_404(Comment.objects.select_related('post'), pk=pk)
    if request.user.pk not in (comment.author_id, comment.post.author_id) and not request.user.is_staff:
        raise PermissionDenied
    comment.delete()
    return redirect(comment.post)


@login_required
def post_new(request):
    form = PostForm(request.POST or None)
    if request.method == 'POST' and blocked(request, 'post', 20):
        form.add_error(None, 'Troppi post in poco tempo: riprova tra qualche minuto.')
    elif request.method == 'POST' and form.is_valid():
        record(request, 'post', 10 * 60)
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('post_detail', pk=post.pk)
    return render(request, 'blog/form.html', {'form': form, 'title': 'Nuovo post', 'button': 'Salva bozza'})


@login_required
def post_edit(request, pk):
    post = own_post(request, pk)
    old_text = post.text
    form = PostForm(request.POST or None, instance=post)
    if request.method == 'POST' and form.is_valid():
        post = form.save(commit=False)
        if post.text != old_text:  # the on-chain proof no longer matches the text
            post.hash = post.TxId = None
        post.save()
        return redirect('post_detail', pk=post.pk)
    return render(request, 'blog/form.html', {'form': form, 'title': 'Modifica post', 'button': 'Salva'})


@login_required
def post_draft_list(request):
    drafts = Post.objects.filter(published_date__isnull=True, author=request.user).order_by('created_date')
    return render(request, 'blog/post_draft_list.html', {'posts': drafts})


@login_required
@require_POST
def post_publish(request, pk):
    post = own_post(request, pk)
    if not post.published_date:  # ripubblicare non deve riportare in cima un post vecchio
        post.publish()
    return redirect('post_detail', pk=pk)


@login_required
@require_POST
def post_remove(request, pk):
    own_post(request, pk).delete()
    return redirect('post_list')


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == 'POST':
        if blocked(request, 'register', 10) or blocked(request, 'register-try', 20):
            messages.error(request, 'Troppe registrazioni da questo indirizzo: riprova più tardi.')
            form = RegisterForm()  # vuoto: gli errori direbbero ancora quali nomi esistono
        else:
            record(request, 'register-try', 60 * 60)  # anche gli invii respinti contano
            if form.is_valid():
                try:
                    with transaction.atomic():
                        form.save()
                except IntegrityError:  # lo stesso nome inviato due volte nello stesso istante
                    form.add_error('username', 'Questo nome utente è già in uso.')
                else:
                    record(request, 'register', 60 * 60)
                    messages.success(request, 'Registrazione completata, ora accedi.')
                    return redirect('login')
    return render(request, 'blog/form.html', {'form': form, 'title': 'Registrati', 'button': 'Crea account'})


def tutorial(request):
    return render(request, 'blog/tutorial.html')


def ip(request):
    return render(request, 'blog/ip.html', {'ip': request.META.get('REMOTE_ADDR')})


@login_required
def id_utente(request):
    return render(request, 'blog/id_utente.html')


@login_required
def list_specific_user(request):
    # Solo chi ha pubblicato: gli altri account e il numero di bozze restano privati
    users = (User.objects.filter(is_active=True)
             .annotate(total=Count('post', filter=Q(post__published_date__isnull=False)))
             .filter(total__gt=0).order_by('-total', 'username'))
    return render(request, 'blog/user_stats.html', {'users': users})


def string(request):
    total = published().filter(text__icontains='post').count()
    return render(request, 'blog/string.html', {'total': total})


def writeOnchain(request):
    """Public list of on-chain proofs; staff can send the missing ones."""
    if request.method == 'POST':
        return send_pending(request)
    proofs = published().exclude(TxId=None)
    return render(request, 'blog/onchain.html', {'posts': proofs})


@staff_only
def send_pending(request):
    for post in published().filter(TxId=None):
        try:
            post.writeOnchain()
        except ChainError as error:
            messages.error(request, str(error))
            break
    return redirect('write_onchain')


def posts(request):
    """JSON feed of the latest 20 posts published in the last hour."""
    recent = published().filter(published_date__gte=timezone.now() - datetime.timedelta(hours=1))[:20]
    return JsonResponse([{
        'published_date': p.published_date, 'title': p.title, 'text': p.text,
        'author': p.author.username, 'hash': p.hash, 'TxId': p.TxId,
    } for p in recent], safe=False)


class ChangePassword(SuccessMessageMixin, PasswordChangeView):
    """Con il nostro modello: quello già pronto di Django mostra a tutti l'indirizzo dell'amministrazione."""
    template_name = 'blog/form.html'
    success_url = reverse_lazy('post_list')
    success_message = 'Password cambiata.'
    extra_context = {'title': 'Cambia password', 'button': 'Salva'}

    def post(self, request, *args, **kwargs):
        if blocked(request, 'password', 5):
            messages.error(request, 'Troppi tentativi: riprova tra 15 minuti.')
            return redirect('password_change')
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        if 'old_password' in form.errors:
            record(self.request, 'password', 15 * 60)
        return super().form_invalid(form)
