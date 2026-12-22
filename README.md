# My Blog

    python -m venv venv && source venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py createsuperuser
    python manage.py runserver

Test: `python manage.py test`

Blockchain (facoltativa): installare `web3` e impostare `ETH_RPC_URL` (nodo Sepolia) e `ETH_PRIVATE_KEY`
(wallet di sola prova). Non salvare mai chiavi nel repository.

In produzione: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=0`, `DJANGO_ALLOWED_HOSTS`.
