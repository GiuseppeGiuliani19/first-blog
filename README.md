# My Blog

Blog in Django con registrazione, bozze, like, commenti, ricerca, feed RSS (`/feed/`) e, facoltativa, la scrittura degli hash su Ethereum.

    python -m venv venv && source venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver

Test: `python manage.py test`

Blockchain (facoltativa): installare `web3` e impostare `ETH_RPC_URL` (nodo Sepolia) e `ETH_PRIVATE_KEY`
(wallet di sola prova). Non salvare mai chiavi nel repository.

## In produzione

    export DJANGO_DEBUG=0 DJANGO_SECRET_KEY=una-chiave-lunga-e-casuale DJANGO_ALLOWED_HOSTS=esempio.it
    export DJANGO_CSRF_ORIGINS=https://esempio.it
    python manage.py collectstatic --noinput
    gunicorn mysite.wsgi

CSS e pannello di amministrazione li serve whitenoise; `gunicorn` va installato a parte.
