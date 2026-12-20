"""Tests for nhuybot core: Block, Proof-of-Work, Chain persistence, wallets,
transactions, validation and mempool.

Run from the project root:  python3 tests/test_nhuybot.py -v
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import nhuybot

MAX_POW_ITERATIONS = 100000


def mine(block):
    """Increment nonce until the block satisfies PoW.

    Returns True if a valid nonce was found within MAX_POW_ITERATIONS.
    """
    for nonce in range(MAX_POW_ITERATIONS):
        block.nonce = nonce
        if block.is_valid_proof():
            return True
    return False


def make_funded_chain(tempdir, address, amount):
    """Build a funded-chain fixture: genesis + one mined coinbase block.

    The single mined block (difficulty 1, nonce brute-forced here) holds a
    coinbase-style tx crediting `amount` to `address`. The chain is also
    saved to <tempdir>/chain.json. Returns the in-memory Chain.
    """
    chain = nhuybot.Chain([nhuybot.create_genesis()])
    payload = {
        "from": "system",
        "to": address,
        "amount": amount,
        "fee": 0,
        "timestamp": 1700000001,
    }
    coinbase = {
        **payload,
        "tx_id": nhuybot.sha256_hex(nhuybot.canonical(payload)),
        "signature": "",
    }
    block = nhuybot.Block(
        index=1,
        timestamp=1700000001.0,
        transactions=[coinbase],
        prev_hash=chain.latest_hash,
        difficulty=1,
    )
    if not mine(block):
        raise AssertionError(
            "could not mine fixture block within %d iterations"
            % MAX_POW_ITERATIONS
        )
    chain.add_block(block)
    chain.save(Path(tempdir) / "chain.json")
    return chain


class BlockTests(unittest.TestCase):
    def test_block_hash_is_64_hex(self):
        block = nhuybot.Block(
            index=1, timestamp=1700000000.0, transactions=[], prev_hash="0" * 64
        )
        h = block.compute_hash()
        self.assertEqual(len(h), 64)
        self.assertTrue(
            re.fullmatch(r"[0-9a-f]{64}", h),
            "block hash is not 64 lowercase hex chars: %r" % h,
        )

    def test_pow_difficulty_1(self):
        block = nhuybot.Block(
            index=1,
            timestamp=1700000000.0,
            transactions=[],
            prev_hash="0" * 64,
            difficulty=1,
        )
        found = mine(block)
        self.assertTrue(
            found, "no valid nonce found within %d iterations" % MAX_POW_ITERATIONS
        )
        self.assertTrue(block.compute_hash().startswith("0"))


class ChainTests(unittest.TestCase):
    def _mined_next_block(self, chain, prev_hash=None):
        """Mine a valid PoW block on top of chain (difficulty 1 for speed).

        prev_hash defaults to the chain tip; pass an explicit value to
        build a block that is otherwise valid.
        """
        block = nhuybot.Block(
            index=chain.latest.index + 1,
            timestamp=1700000001.0,
            transactions=[],
            prev_hash=prev_hash if prev_hash is not None else chain.latest_hash,
            difficulty=1,
        )
        self.assertTrue(mine(block), "could not mine fixture block")
        return block

    def test_add_block_rejects_wrong_prev_hash(self):
        chain = nhuybot.Chain([nhuybot.create_genesis()])
        # Mine the block so PoW is valid and index is correct: only the
        # prev_hash mismatch can cause rejection.
        bad = self._mined_next_block(chain, prev_hash="f" * 64)
        with self.assertRaises(nhuybot.ChainError):
            chain.add_block(bad)

    def test_add_block_rejects_bad_pow(self):
        chain = nhuybot.Chain([nhuybot.create_genesis()])
        # Correct prev_hash and index, but nonce=0 at difficulty 4 cannot
        # satisfy PoW (genesis hash is deterministic: fixed timestamp).
        bad = nhuybot.Block(
            index=1,
            timestamp=1700000001.0,
            transactions=[],
            prev_hash=chain.latest_hash,
            nonce=0,
            difficulty=4,
        )
        with self.assertRaises(nhuybot.ChainError):
            chain.add_block(bad)

    def test_chain_save_load_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chain.json"
            chain = nhuybot.Chain([nhuybot.create_genesis()])
            chain.add_block(self._mined_next_block(chain))

            chain.save(path)

            # JSON shape is pinned: {"blocks": [block_dict, ...]}
            raw = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(set(raw.keys()), {"blocks"})
            self.assertEqual(raw["blocks"], [b.to_dict() for b in chain.blocks])

            loaded = nhuybot.Chain.load(path)
            self.assertEqual(
                [b.to_dict() for b in loaded.blocks],
                [b.to_dict() for b in chain.blocks],
            )

    def test_load_or_create_creates_genesis_when_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chain.json"
            chain = nhuybot.Chain.load_or_create(path)
            self.assertEqual(len(chain.blocks), 1)
            genesis = chain.blocks[0]
            self.assertEqual(genesis.index, 0)
            self.assertEqual(genesis.prev_hash, "0" * 64)
            self.assertEqual(genesis.transactions, [])


class WalletTests(unittest.TestCase):
    def test_address_format_and_determinism(self):
        priv = "deadbeef"
        addr1 = nhuybot.derive_address(nhuybot.derive_public(priv))
        addr2 = nhuybot.derive_address(nhuybot.derive_public(priv))
        self.assertEqual(addr1, addr2)
        self.assertTrue(
            re.fullmatch(r"NHU[0-9a-f]{12}", addr1),
            "address does not match NHU + 12 lowercase hex chars: %r" % addr1,
        )

    def test_sign_verify_roundtrip(self):
        wallet = nhuybot.new_wallet()
        payload = {"to": "NHU0123456789ab", "amount": 5, "fee": 0}
        sig = nhuybot.sign_payload(wallet["private_key"], payload)
        self.assertTrue(
            nhuybot.verify_payload(wallet["private_key"], payload, sig)
        )

    def test_verify_fails_with_wrong_private_key(self):
        w1 = nhuybot.new_wallet()
        w2 = nhuybot.new_wallet()
        payload = {"to": "NHU0123456789ab", "amount": 5}
        sig = nhuybot.sign_payload(w1["private_key"], payload)
        self.assertFalse(
            nhuybot.verify_payload(w2["private_key"], payload, sig)
        )


class WalletStoreTests(unittest.TestCase):
    def test_wallet_store_new_persists(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "wallets.json"
            store = nhuybot.WalletStore(path)
            w1 = store.new()
            w2 = store.new()
            self.assertEqual(len(store.list()), 2)

            reopened = nhuybot.WalletStore(path)
            self.assertEqual(len(reopened.list()), 2)
            self.assertEqual(reopened.list(), store.list())
            found = reopened.get(w1["address"])
            self.assertIsNotNone(found)
            self.assertEqual(found["address"], w1["address"])
            self.assertEqual(found["private_key"], w1["private_key"])
            self.assertIsNone(reopened.get("NHUffffffffffff"))


class TransactionTests(unittest.TestCase):
    def test_build_transaction_fields_and_tx_id_stable(self):
        wallet = nhuybot.new_wallet()
        to_addr = nhuybot.derive_address(nhuybot.derive_public("someone-else"))
        # Freeze the clock so the two builds see literally identical inputs.
        with mock.patch("time.time", return_value=1700000000.0):
            tx1 = nhuybot.build_transaction(wallet, to_addr, 10, 1)
            tx2 = nhuybot.build_transaction(wallet, to_addr, 10, 1)
        self.assertEqual(tx1["tx_id"], tx2["tx_id"])
        self.assertEqual(
            set(tx1.keys()), set(nhuybot.TX_FIELDS) | {"tx_id", "signature"}
        )
        for field in nhuybot.TX_FIELDS:
            self.assertIn(field, tx1)
        self.assertEqual(tx1["from"], wallet["address"])
        self.assertEqual(tx1["to"], to_addr)
        self.assertEqual(tx1["amount"], 10)
        self.assertEqual(tx1["fee"], 1)
        self.assertEqual(tx1["timestamp"], 1700000000)
        # tx_id is the SHA-256 of the canonical TX_FIELDS payload, and the
        # signature covers that same payload.
        payload = {field: tx1[field] for field in nhuybot.TX_FIELDS}
        self.assertEqual(
            tx1["tx_id"], nhuybot.sha256_hex(nhuybot.canonical(payload))
        )
        self.assertTrue(
            nhuybot.verify_payload(
                wallet["private_key"], payload, tx1["signature"]
            )
        )

    def test_confirmed_balance_math(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            stranger = nhuybot.new_wallet()
            self.assertEqual(
                nhuybot.confirmed_balance(sender["address"], chain), 100
            )

            tx = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            block = nhuybot.Block(
                index=chain.latest.index + 1,
                timestamp=1700000002.0,
                transactions=[tx],
                prev_hash=chain.latest_hash,
                difficulty=1,
            )
            self.assertTrue(mine(block), "could not mine balance fixture block")
            chain.add_block(block)

            # 100 funded, minus 30 sent, minus 1 fee.
            self.assertEqual(
                nhuybot.confirmed_balance(sender["address"], chain), 69
            )
            self.assertEqual(
                nhuybot.confirmed_balance(recipient["address"], chain), 30
            )
            self.assertEqual(
                nhuybot.confirmed_balance(stranger["address"], chain), 0
            )


class ValidateTxTests(unittest.TestCase):
    def test_validate_tx_accepts_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            tx = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            self.assertIsNone(nhuybot.validate_tx(tx, chain, store, set()))

    def test_validate_tx_rejects_overspend(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            tx = nhuybot.build_transaction(sender, recipient["address"], 150, 0)
            result = nhuybot.validate_tx(tx, chain, store, set())
            self.assertIsNotNone(result)
            self.assertIsInstance(result, str)

    def test_validate_tx_rejects_bad_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            # Tamper the amount after signing: 40 + fee 1 still fits the
            # 100 balance, so only the signature check can fail.
            tx = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            tx["amount"] = 40
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))
            # A non-ASCII signature makes hmac.compare_digest raise
            # TypeError; validate_tx must report it as invalid instead of
            # propagating (parked review finding).
            tx2 = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            tx2["signature"] = "ñ" * 64
            self.assertIsNotNone(nhuybot.validate_tx(tx2, chain, store, set()))

    def test_validate_tx_rejects_double_spend(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            tx = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            # tx_id already pending in the mempool -> rejected.
            self.assertIsNotNone(
                nhuybot.validate_tx(tx, chain, store, {tx["tx_id"]})
            )
            # ... and once mined into a block, the chain check rejects it.
            block = nhuybot.Block(
                index=chain.latest.index + 1,
                timestamp=1700000002.0,
                transactions=[tx],
                prev_hash=chain.latest_hash,
                difficulty=1,
            )
            self.assertTrue(mine(block), "could not mine double-spend block")
            chain.add_block(block)
            self.assertIsNotNone(
                nhuybot.validate_tx(tx, chain, store, set())
            )

    def test_validate_tx_rejects_mutated_tx_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            tx = nhuybot.build_transaction(sender, recipient["address"], 30, 1)
            # Sanity: the untouched tx validates.
            self.assertIsNone(nhuybot.validate_tx(tx, chain, store, set()))
            # The signature covers TX_FIELDS only, so mutating tx_id keeps
            # the signature valid — but the id no longer matches the signed
            # payload and must be rejected (N copies of one spend must not
            # all validate).
            mutated = {**tx, "tx_id": "f" * 64}
            self.assertIsNotNone(
                nhuybot.validate_tx(mutated, chain, store, set())
            )
            mutated2 = {**tx, "tx_id": "e" * 64}
            self.assertIsNotNone(
                nhuybot.validate_tx(mutated2, chain, store, set())
            )
            # tx_id stripped entirely (tx.get -> None) must fail too.
            stripped = {k: v for k, v in tx.items() if k != "tx_id"}
            self.assertIsNotNone(
                nhuybot.validate_tx(stripped, chain, store, set())
            )

    def test_validate_tx_rejects_self_send(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            tx = nhuybot.build_transaction(sender, sender["address"], 10, 0)
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))

    def test_validate_tx_rejects_unknown_sender(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            # Fund the stranger's address on-chain but never put the wallet
            # in the store: the missing-wallet check is the only one that
            # can fail (the 100 balance covers the 10 NHU send).
            stranger = nhuybot.new_wallet()
            chain = make_funded_chain(tmp, stranger["address"], 100)
            recipient = nhuybot.new_wallet()
            tx = nhuybot.build_transaction(
                stranger, recipient["address"], 10, 0
            )
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))

    def test_validate_tx_rejects_bad_address_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = nhuybot.WalletStore(Path(tmp) / "wallets.json")
            sender = store.new()
            chain = make_funded_chain(tmp, sender["address"], 100)
            recipient = nhuybot.new_wallet()
            # to="BAD" -> rejected.
            tx = nhuybot.build_transaction(sender, "BAD", 10, 0)
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))
            # lowercase prefix -> rejected.
            tx = nhuybot.build_transaction(
                sender, "nhu0123456789ab", 10, 0
            )
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))
            # bad from address -> rejected.
            tx = nhuybot.build_transaction(sender, recipient["address"], 10, 0)
            tx["from"] = "BAD"
            self.assertIsNotNone(nhuybot.validate_tx(tx, chain, store, set()))


class MempoolTests(unittest.TestCase):
    def test_mempool_add_list_ids_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mempool.json"
            pool = nhuybot.Mempool(path)
            w1 = nhuybot.new_wallet()
            w2 = nhuybot.new_wallet()
            tx1 = nhuybot.build_transaction(w1, w2["address"], 5, 0)
            tx2 = nhuybot.build_transaction(w1, w2["address"], 7, 1)
            pool.add(tx1)
            pool.add(tx2)
            self.assertEqual(pool.list(), [tx1, tx2])
            self.assertEqual(pool.ids(), {tx1["tx_id"], tx2["tx_id"]})
            pool.save()
            reloaded = nhuybot.Mempool.load(path)
            self.assertEqual(reloaded.list(), [tx1, tx2])
            self.assertEqual(reloaded.ids(), {tx1["tx_id"], tx2["tx_id"]})

    def test_mempool_load_missing_file_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mempool.json"
            pool = nhuybot.Mempool.load(path)
            self.assertEqual(pool.list(), [])
            self.assertEqual(pool.ids(), set())


if __name__ == "__main__":
    unittest.main()
