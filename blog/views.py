import datetime

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import PostForm, RegisterForm
from .models import Like, Post
from .utils import ChainError


def published():
    return (Post.objects.filter(published_date__isnull=False)
            .select_related('author').prefetch_related('liked').order_by('-published_date'))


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
        post = get_object_or_404(published(), pk=post_id if post_id.isdigit() else 0)
        like, created = Like.objects.get_or_create(user=request.user, post=post)
        if post.liked.filter(pk=request.user.pk).exists():
            post.liked.remove(request.user)
            like.value = 'Unlike'
        else:
            post.liked.add(request.user)
            like.value = 'Like'
        like.save()
        return redirect('post_list')
    return render(request, 'blog/post_list.html', {'posts': published()})


def search(request):
    query = (request.GET.get('q') or request.POST.get('searched') or '').strip()
    results = published().filter(Q(title__icontains=query) | Q(text__icontains=query)) if query else []
    return render(request, 'blog/search.html', {'searched': query, 'posts': results})


def post_detail(request, pk):
    post = get_object_or_404(Post, pk=pk)
    owner = post.author == request.user or request.user.is_staff
    if not post.published_date and not owner:
        raise PermissionDenied
    return render(request, 'blog/post_detail.html', {'post': post, 'owner': owner})


@login_required
def post_new(request):
    form = PostForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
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
    own_post(request, pk).publish()
    return redirect('post_detail', pk=pk)


@login_required
@require_POST
def post_remove(request, pk):
    own_post(request, pk).delete()
    return redirect('post_list')


def register(request):
    form = RegisterForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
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
    users = User.objects.filter(is_active=True).annotate(total=Count('post')).order_by('-total', 'username')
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


@staff_member_required
def send_pending(request):
    for post in published().filter(TxId=None):
        try:
            post.writeOnchain()
        except ChainError as error:
            messages.error(request, str(error))
            break
    return redirect('write_onchain')


def posts(request):
    """JSON feed of posts published in the last hour."""
    recent = published().filter(published_date__gte=timezone.now() - datetime.timedelta(hours=1))
    return JsonResponse([{
        'published_date': p.published_date, 'title': p.title, 'text': p.text,
        'author': p.author.username, 'hash': p.hash, 'TxId': p.TxId,
    } for p in recent], safe=False)
