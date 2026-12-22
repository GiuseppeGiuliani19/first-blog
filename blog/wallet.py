"""Crea un wallet di prova senza collegarsi a nessun nodo:  python blog/wallet.py

La chiave privata compare solo qui a schermo: copiala in ETH_PRIVATE_KEY, mai in un file del repository,
e usala soltanto sulla rete di prova Sepolia.
"""

if __name__ == '__main__':
    from eth_account import Account  # installato insieme a web3

    account = Account.create()
    print('Indirizzo:', account.address)
    print('Chiave privata:', '0x' + account.key.hex().removeprefix('0x'))
