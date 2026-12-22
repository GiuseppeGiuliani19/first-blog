# My Blog

Blog in Django con registrazione, bozze, like, commenti, ricerca, feed RSS (`/feed/`) e, facoltativa, la scrittura degli hash su Ethereum.

    python -m venv venv
    venv\Scripts\activate            # Windows
    source venv/bin/activate         # Linux e macOS
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver

Test: `python manage.py test`

Blockchain (facoltativa): installare `web3` e impostare `ETH_RPC_URL` (nodo Sepolia) e `ETH_PRIVATE_KEY`
(wallet di sola prova). Non salvare mai chiavi nel repository.

## In produzione

I comandi sono per un server Linux: `gunicorn` non funziona su Windows.

    export DJANGO_DEBUG=0 DJANGO_SECRET_KEY=una-chiave-lunga-e-casuale DJANGO_ALLOWED_HOSTS=esempio.it
    export DJANGO_CSRF_ORIGINS=https://esempio.it
    python manage.py collectstatic --noinput
    gunicorn mysite.wsgi

CSS e pannello di amministrazione li serve whitenoise; `gunicorn` va installato a parte.

## Sicurezza

- Chiavi e password stanno solo nelle variabili d'ambiente. Con `DJANGO_DEBUG=0` il sito non parte senza `DJANGO_SECRET_KEY`.
- Dopo 10 password sbagliate in 15 minuti l'indirizzo viene bloccato, anche su `/admin/`. Il conteggio è in memoria: con più processi gunicorn vale per ogni processo, quindi in quel caso configura una cache condivisa (`CACHES`).
- Dietro un proxy imposta `BEHIND_PROXY=1`, altrimenti tutti i visitatori sembrano avere lo stesso indirizzo.
- Il file `db.sqlite3` non va nel repository né in una cartella servita dal sito.
