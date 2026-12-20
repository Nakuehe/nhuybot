"""Core of the nhuybot simulated cryptocurrency.

Provides Block with proof-of-work, Chain with JSON persistence, and
wallets with a toy signature scheme, part of a zero-dependency
single-file project (Python 3.9+, stdlib only). Transactions, mining,
and the CLI are added to this module in later increments.
"""

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from typing import Optional

COIN_NAME = "nhuybot"
DISPLAY_NAME = "NhuyBot"
TICKER = "NHU"
BLOCK_REWARD = 50
DEFAULT_DIFFICULTY = 4  # leading hex zeros required in a block hash


def canonical(obj) -> str:
    """Deterministic JSON serialization used for hashing and persistence."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def sha256_hex(data: str) -> str:
    """SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def get_data_dir() -> Path:
    """Directory for chain/wallet/mempool JSON files.

    Honors the NHUYBOT_HOME environment variable; defaults to
    <script_dir>/data. Does not create the directory.
    """
    env = os.environ.get("NHUYBOT_HOME")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent / "data"


class Block:
    """A block in the chain."""

    def __init__(
        self,
        index: int,
        timestamp: float,
        transactions: list,
        prev_hash: str,
        nonce: int = 0,
        difficulty: int = DEFAULT_DIFFICULTY,
    ):
        self.index = index
        self.timestamp = timestamp
        self.transactions = transactions
        self.prev_hash = prev_hash
        self.nonce = nonce
        self.difficulty = difficulty

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "transactions": self.transactions,
            "prev_hash": self.prev_hash,
            "nonce": self.nonce,
            "difficulty": self.difficulty,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "Block":
        return cls(
            index=d["index"],
            timestamp=d["timestamp"],
            transactions=d["transactions"],
            prev_hash=d["prev_hash"],
            nonce=d["nonce"],
            difficulty=d["difficulty"],
        )

    def compute_hash(self) -> str:
        return sha256_hex(canonical(self.to_dict()))

    def is_valid_proof(self) -> bool:
        return self.compute_hash().startswith("0" * self.difficulty)


def create_genesis() -> Block:
    """Genesis block: index 0, empty transactions, no reward.

    The timestamp is fixed at 0.0 so the genesis hash is deterministic
    across runs and machines.
    """
    return Block(index=0, timestamp=0.0, transactions=[], prev_hash="0" * 64)


class ChainError(Exception):
    """Raised for invalid chain operations or corrupt chain data."""


class Chain:
    """An ordered list of blocks with validation and JSON persistence."""

    def __init__(self, blocks: Optional[list] = None):
        self.blocks = list(blocks) if blocks is not None else []

    @property
    def latest(self) -> Block:
        if not self.blocks:
            raise ChainError("chain is empty")
        return self.blocks[-1]

    @property
    def latest_hash(self) -> str:
        return self.latest.compute_hash()

    def add_block(self, block: Block) -> None:
        """Append block, rejecting invalid ones with ChainError."""
        latest = self.latest
        tip = self.latest_hash
        if block.prev_hash != tip:
            raise ChainError(
                f"prev_hash mismatch: block {block.index} has "
                f"{block.prev_hash}, chain tip is {tip}"
            )
        if block.index != latest.index + 1:
            raise ChainError(
                f"index mismatch: expected {latest.index + 1}, got {block.index}"
            )
        if not block.is_valid_proof():
            raise ChainError(
                f"block {block.index} fails proof-of-work "
                f"(difficulty {block.difficulty})"
            )
        self.blocks.append(block)

    def save(self, path) -> None:
        """Write the chain to path as canonical JSON: {"blocks": [...]}."""
        data = {"blocks": [b.to_dict() for b in self.blocks]}
        Path(path).write_text(canonical(data), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Chain":
        """Read the chain from path; raises ChainError on bad data."""
        p = Path(path)
        try:
            raw = p.read_text(encoding="utf-8")
        except OSError as exc:
            raise ChainError(f"cannot read chain file {p}: {exc}")
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise ChainError(f"corrupt chain file {p}: invalid JSON ({exc})")
        if not isinstance(data, dict) or not isinstance(data.get("blocks"), list):
            raise ChainError(
                f"corrupt chain file {p}: expected JSON object with a 'blocks' list"
            )
        try:
            blocks = [Block.from_dict(b) for b in data["blocks"]]
        except (KeyError, TypeError) as exc:
            raise ChainError(f"corrupt chain file {p}: bad block entry ({exc})")
        return cls(blocks)

    @classmethod
    def load_or_create(cls, path) -> "Chain":
        """Load the chain from path, or a fresh genesis chain if missing."""
        p = Path(path)
        if not p.exists():
            return cls([create_genesis()])
        return cls.load(p)


def derive_public(private_key: str) -> str:
    """Derive a public key from a private key (deliberately toy-grade)."""
    return sha256_hex("nhuybot-pub:" + private_key)


def derive_address(public_key: str) -> str:
    """Derive an address: NHU + first 12 hex chars of the public-key hash."""
    return TICKER + sha256_hex(public_key)[:12]


def new_wallet() -> dict:
    """Create a fresh wallet dict with a random 32-byte hex private key."""
    private_key = secrets.token_hex(32)
    public_key = derive_public(private_key)
    return {
        "address": derive_address(public_key),
        "private_key": private_key,
        "public_key": public_key,
        "created_at": time.time(),
    }


def sign_payload(private_key: str, payload: dict) -> str:
    """TOY signature: HMAC-SHA256 over the canonical payload.

    Not real cryptography: the private key doubles as the HMAC key, so
    anyone holding it can forge signatures. It exists only to give the
    simulation a verifiable ownership signal.
    """
    msg = canonical(payload).encode("utf-8")
    return hmac.new(private_key.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_payload(private_key: str, payload: dict, signature: str) -> bool:
    """Check a signature by recomputing the HMAC and comparing digests."""
    expected = sign_payload(private_key, payload)
    return hmac.compare_digest(expected, signature)


class WalletStore:
    """A collection of wallets persisted as a JSON list at path."""

    def __init__(self, path):
        self.path = Path(path)
        self.wallets = []
        if self.path.exists():
            try:
                raw = self.path.read_text(encoding="utf-8")
            except OSError as exc:
                raise ValueError(f"cannot read wallet file {self.path}: {exc}")
            try:
                data = json.loads(raw)
            except ValueError as exc:
                raise ValueError(
                    f"corrupt wallet file {self.path}: invalid JSON ({exc})"
                )
            if not isinstance(data, list):
                raise ValueError(
                    f"corrupt wallet file {self.path}: expected a JSON list"
                )
            self.wallets = data

    def list(self) -> list:
        """All wallets, in creation order."""
        return list(self.wallets)

    def get(self, address: str) -> Optional[dict]:
        """Return the wallet with this address, or None."""
        for w in self.wallets:
            if w.get("address") == address:
                return w
        return None

    def new(self) -> dict:
        """Create a wallet, add it to the store, and persist."""
        wallet = new_wallet()
        self.wallets.append(wallet)
        self.save()
        return wallet

    def save(self) -> None:
        """Write wallets to path as canonical JSON, creating parent dirs."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(canonical(self.wallets), encoding="utf-8")
