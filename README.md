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
    export ADMIN_PATH=uffici-7f3k            # indirizzo segreto dell'amministrazione; senza, è spenta
    export ALERT_EMAIL=tu@esempio.it         # facoltativa: avvisi sui tentativi di accesso
    export EMAIL_HOST=smtp.esempio.it EMAIL_USER=tu@esempio.it EMAIL_PASSWORD=la-password   # facoltative
    python manage.py collectstatic --noinput
    gunicorn mysite.wsgi

CSS e pannello di amministrazione li serve whitenoise; `gunicorn` va installato a parte.

## Sicurezza

- Chiavi e password stanno solo nelle variabili d'ambiente. Con `DJANGO_DEBUG=0` il sito non parte senza `DJANGO_SECRET_KEY`.
- Nel database le password sono solo hash (PBKDF2): nessuno può leggerle, nemmeno chi gestisce il sito.
- Dopo 5 password sbagliate in 15 minuti l'indirizzo viene bloccato (per IPv6 l'intera rete /64). Dal sesto tentativo parte un avviso: lo vedono il titolare dell'account al prossimo accesso e l'amministrazione, e arriva per email se è configurata.
- Limiti contro gli abusi, validi per tutti i processi del sito: 20 post (fino a 20.000 caratteri) e 20 commenti ogni 10 minuti, 10 registrazioni l'ora.
- Chi dimentica la password la riceve nuova da chi gestisce il sito: `python manage.py changepassword nome-utente`.
- L'amministrazione risponde solo all'indirizzo scelto con `ADMIN_PATH`; tutte le pagine riservate danno «pagina non trovata» a chi non è autorizzato.
- Le bozze le vede solo chi le ha scritte; l'elenco degli autori mostra solo chi ha pubblicato qualcosa.
- Dietro un proxy imposta `BEHIND_PROXY=1`, altrimenti tutti i visitatori sembrano avere lo stesso indirizzo.
- Il file `db.sqlite3` non va nel repository né in una cartella servita dal sito.
