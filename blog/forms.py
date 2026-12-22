import re

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Post


class PostForm(forms.ModelForm):
    class Meta:
        model = Post
        fields = ('title', 'text')
        labels = {'title': 'Titolo', 'text': 'Testo'}

    def clean(self):
        data = super().clean()
        if re.search('hack', f"{data.get('title', '')} {data.get('text', '')}", re.IGNORECASE):
            raise forms.ValidationError('Non puoi inserire la parola "hack" nei tuoi post.')
        return data


class RegisterForm(UserCreationForm):
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ['username', 'email', 'password1', 'password2']
