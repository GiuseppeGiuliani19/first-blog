import logging
import os

logger = logging.getLogger(__name__)


class ChainError(Exception):
    pass


def sendTransaction(message):
    """Write `message` in the data of a 0 ETH transaction to ourselves (Sepolia testnet)."""
    rpc, key = os.environ.get('ETH_RPC_URL'), os.environ.get('ETH_PRIVATE_KEY')
    if not rpc or not key:
        raise ChainError('Blockchain non configurata: impostare ETH_RPC_URL e ETH_PRIVATE_KEY.')
    try:
        from web3 import Web3
        w3 = Web3(Web3.HTTPProvider(rpc))
        account = w3.eth.account.from_key(key)
        tx = {
            'to': account.address, 'value': 0, 'data': message.encode(),
            'nonce': w3.eth.get_transaction_count(account.address, 'pending'),
            'gasPrice': w3.eth.gas_price, 'chainId': w3.eth.chain_id,
        }
        tx['gas'] = w3.eth.estimate_gas({**tx, 'from': account.address})
        signed = account.sign_transaction(tx)
        return Web3.to_hex(w3.eth.send_raw_transaction(signed.raw_transaction))
    except Exception as error:
        # Il testo dell'errore può contenere l'indirizzo del nodo con la chiave: resta solo nei log del server
        logger.exception('Transazione non riuscita')
        raise ChainError('Transazione non riuscita: i dettagli sono nei log del server.') from error
