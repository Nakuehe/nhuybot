"""Tests for nhuybot core: Block, Proof-of-Work, Chain persistence, wallets.

Run from the project root:  python3 tests/test_nhuybot.py -v
"""

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
