"""Core of the nhuybot simulated cryptocurrency.

Provides Block with proof-of-work, Chain with JSON persistence, wallets
with a toy signature scheme, transaction building and validation, a
mempool, mining, and the command line interface — a zero-dependency
single-file project (Python 3.9+, stdlib only).
"""

import argparse
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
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
        # Copy so later mutation of the caller's list cannot change the
        # block's transactions.
        self.transactions = list(transactions)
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

    The genesis block is exempt from proof-of-work by design: it is a
    deterministic fixed block seeded directly into new chains (see
    ``Chain.load_or_create``) and never passes through ``Chain.add_block``,
    so its hash is not required to satisfy ``is_valid_proof()`` — at the
    default difficulty it deliberately would not.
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
        # Proof-of-work applies to every appended block. The genesis
        # block is exempt by design (see create_genesis) and is seeded
        # directly, never appended through this method.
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
        # Shape-check the raw entries BEFORE Block.from_dict: its
        # transactions copy (list(...)) would silently turn a string
        # into a list of single characters.
        for i, b in enumerate(data["blocks"]):
            if isinstance(b, dict) and not isinstance(
                b.get("transactions"), list
            ):
                raise ChainError(
                    f"file chuỗi khối hỏng ({p}): khối thứ {i} phải có "
                    "'transactions' dạng danh sách"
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
            for i, entry in enumerate(data):
                if not isinstance(entry, dict) or not isinstance(
                    entry.get("address"), str
                ):
                    raise ValueError(
                        f"file ví hỏng ({self.path}): mục thứ {i} phải là "
                        "ví có 'address' dạng chuỗi"
                    )
            self.wallets = data

    def list(self) -> list:
        """All wallets, in creation order."""
        return list(self.wallets)

    def get(self, address: str) -> Optional[dict]:
        """Return a copy of the wallet with this address, or None.

        The copy keeps callers from mutating the store's internals.
        """
        for w in self.wallets:
            if w.get("address") == address:
                return dict(w)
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


TX_FIELDS = ("from", "to", "amount", "fee", "timestamp")

_ADDRESS_RE = re.compile(r"NHU[0-9a-f]{12}")


def build_transaction(wallet: dict, to_addr: str, amount: int, fee: int) -> dict:
    """Build a transaction from wallet to to_addr, signed and tx_id-stamped.

    The signed payload covers TX_FIELDS; tx_id is the SHA-256 of the
    canonical payload. The wallet dict is only read, never mutated.
    """
    payload = {
        "from": wallet["address"],
        "to": to_addr,
        "amount": amount,
        "fee": fee,
        "timestamp": int(time.time()),
    }
    tx = {**payload}
    tx["tx_id"] = sha256_hex(canonical(payload))
    tx["signature"] = sign_payload(wallet["private_key"], payload)
    return tx


def all_transactions(chain) -> list:
    """All transactions across all blocks of chain, in chain order.

    Returns the blocks' own tx dicts — callers must not mutate them.
    """
    txs = []
    for block in chain.blocks:
        txs.extend(block.transactions)
    return txs


def chain_tx_ids(chain) -> set:
    """Every tx_id in the chain, coinbase txs included."""
    return {tx["tx_id"] for tx in all_transactions(chain)}


def confirmed_balance(address: str, chain) -> int:
    """Confirmed balance for address: amounts received minus amounts sent.

    Per tx: to == address adds amount; from == address subtracts
    amount + fee.
    """
    balance = 0
    for tx in all_transactions(chain):
        if tx["to"] == address:
            balance += tx["amount"]
        if tx["from"] == address:
            balance -= tx["amount"] + tx["fee"]
    return balance


def validate_tx(tx: dict, chain, store, mempool_ids: set) -> Optional[str]:
    """Validate a user transaction; return None if valid, else a message.

    Checks, in order: address format for from/to, from != to, amount
    (int >= 1), fee (int >= 0), sender wallet in the store, signature,
    tx_id integrity (recomputed from the signed payload), duplicate
    tx_id (chain or mempool), and confirmed balance covering amount
    + fee. Coinbase txs ("from": "system") are never validated
    here; if one were passed, the address-format check rejects it.
    Signature verification never propagates exceptions: any failure
    (e.g. TypeError from hmac.compare_digest on a non-ASCII signature)
    counts as invalid.
    """
    sender = tx.get("from")
    recipient = tx.get("to")
    if not isinstance(sender, str) or not _ADDRESS_RE.fullmatch(sender):
        return "Địa chỉ người gửi không hợp lệ."
    if not isinstance(recipient, str) or not _ADDRESS_RE.fullmatch(recipient):
        return "Địa chỉ người nhận không hợp lệ."
    if sender == recipient:
        return "Người gửi và người nhận không được trùng nhau."
    amount = tx.get("amount")
    if not isinstance(amount, int) or isinstance(amount, bool) or amount < 1:
        return "Số tiền gửi phải là số nguyên từ 1 trở lên."
    fee = tx.get("fee")
    if not isinstance(fee, int) or isinstance(fee, bool) or fee < 0:
        return "Phí giao dịch phải là số nguyên từ 0 trở lên."
    wallet = store.get(sender)
    if wallet is None:
        return "Không tìm thấy ví của người gửi."
    payload = {field: tx.get(field) for field in TX_FIELDS}
    try:
        signature_ok = verify_payload(
            wallet["private_key"], payload, tx.get("signature", "")
        )
    except Exception:
        signature_ok = False
    if not signature_ok:
        return "Chữ ký không hợp lệ."
    # Integrity: tx_id must equal the hash of the signed payload, so a
    # valid signature cannot be replayed under a mutated or missing id.
    expected_tx_id = sha256_hex(canonical(payload))
    if tx.get("tx_id") != expected_tx_id:
        return "Mã giao dịch không hợp lệ."
    if expected_tx_id in chain_tx_ids(chain) or expected_tx_id in mempool_ids:
        return "Giao dịch này đã tồn tại trong chuỗi khối hoặc mempool."
    balance = confirmed_balance(sender, chain)
    if balance < amount + fee:
        return (
            f"Số dư không đủ: hiện có {balance}, cần {amount + fee} "
            "(gồm phí)."
        )
    return None


class Mempool:
    """Pending transactions not yet mined, persisted as a JSON list.

    The constructor only records the path (it does not read the file);
    use ``Mempool.load(path)`` to read an existing pool.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.txs = []

    @classmethod
    def load(cls, path) -> "Mempool":
        """Read the mempool from path; a missing file gives an empty pool."""
        pool = cls(path)
        p = pool.path
        if not p.exists():
            return pool
        try:
            raw = p.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(f"cannot read mempool file {p}: {exc}")
        try:
            data = json.loads(raw)
        except ValueError as exc:
            raise ValueError(
                f"corrupt mempool file {p}: invalid JSON ({exc})"
            )
        if not isinstance(data, list):
            raise ValueError(
                f"corrupt mempool file {p}: expected a JSON list"
            )
        for i, entry in enumerate(data):
            if not isinstance(entry, dict) or not isinstance(
                entry.get("tx_id"), str
            ):
                raise ValueError(
                    f"file mempool hỏng ({p}): mục thứ {i} phải là giao dịch "
                    "có 'tx_id' dạng chuỗi"
                )
        pool.txs = data
        return pool

    def add(self, tx) -> None:
        """Append a transaction to the pool."""
        self.txs.append(tx)

    def replace(self, txs) -> None:
        """Replace the pool's contents with a copy of txs."""
        self.txs = list(txs)

    def list(self) -> list:
        """All pending transactions, in arrival order."""
        return list(self.txs)

    def ids(self) -> set:
        """The tx_ids of all pending transactions."""
        return {tx["tx_id"] for tx in self.txs}

    def save(self) -> None:
        """Write the pool to path as canonical JSON, creating parent dirs."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(canonical(self.txs), encoding="utf-8")


def _resolve_difficulty(explicit: Optional[int]) -> int:
    """Resolve the PoW difficulty.

    Order: explicit argument > NHUYBOT_DIFFICULTY environment variable >
    DEFAULT_DIFFICULTY. A non-integer environment value is a clear error,
    and the difficulty must be at least 1 (a difficulty below 1 would
    make the proof-of-work check vacuously true).
    """
    if explicit is not None:
        difficulty = explicit
    else:
        env_value = os.environ.get("NHUYBOT_DIFFICULTY")
        if env_value is not None:
            try:
                difficulty = int(env_value)
            except ValueError:
                raise ValueError(
                    f"NHUYBOT_DIFFICULTY phải là số nguyên, nhận được: {env_value!r}"
                ) from None
        else:
            difficulty = DEFAULT_DIFFICULTY
    if difficulty < 1:
        raise ValueError("Độ khó phải là số nguyên từ 1 trở lên.")
    return difficulty


def mine_block(
    chain, store, mempool, miner_address: str, difficulty: Optional[int] = None
) -> Block:
    """Mine the next block on top of ``chain`` and persist everything.

    Every pending mempool transaction is re-validated with
    ``validate_tx(tx, chain, store, set())`` — the mempool-ids set is
    empty because the transaction being mined is by definition pending,
    so the mempool duplicate check would be redundant while the chain
    duplicate check still applies. Invalid transactions (and entries
    that are not transaction objects at all) are dropped with a warning
    on stderr; mining continues with the rest. On top of the per-tx
    validation, a per-sender aggregate cap drops any tx whose
    cumulative (amount + fee) together with the already-included txs
    from the same sender would exceed that sender's confirmed balance —
    defense in depth for hand-edited mempool files, since validate_tx
    cannot see same-sender pending spends. The coinbase transaction
    pays ``BLOCK_REWARD`` plus the fees of all included transactions to
    ``miner_address``. Proof-of-work is brute-forced over the nonce, the
    block is appended via ``chain.add_block``, the mined transactions
    leave the mempool, and the chain is saved to ``<data dir>/chain.json``
    together with the mempool at its own path.
    """
    difficulty = _resolve_difficulty(difficulty)

    included = []
    remaining = []
    spent_by_sender = {}
    for tx in mempool.list():
        if not isinstance(tx, dict):
            print(
                "Cảnh báo: bỏ qua mục không phải giao dịch trong mempool.",
                file=sys.stderr,
            )
            remaining.append(tx)
            continue
        error = validate_tx(tx, chain, store, set())
        if error is not None:
            print(
                f"Cảnh báo: bỏ qua giao dịch không hợp lệ: {error}",
                file=sys.stderr,
            )
            remaining.append(tx)
            continue
        sender = tx["from"]
        cost = tx["amount"] + tx["fee"]
        cumulative = spent_by_sender.get(sender, 0)
        balance = confirmed_balance(sender, chain)
        if cumulative + cost > balance:
            print(
                f"Cảnh báo: bỏ qua giao dịch của {sender} vì vượt số dư "
                f"(đã tính {cumulative}, cần thêm {cost}, "
                f"số dư {balance}).",
                file=sys.stderr,
            )
            remaining.append(tx)
            continue
        spent_by_sender[sender] = cumulative + cost
        included.append(tx)

    fees = sum(tx["fee"] for tx in included)
    payload = {
        "from": "system",
        "to": miner_address,
        "amount": BLOCK_REWARD + fees,
        "fee": 0,
        "timestamp": int(time.time()),
    }
    coinbase = {
        **payload,
        "tx_id": sha256_hex(canonical(payload)),
        "signature": "",
    }
    block = Block(
        index=chain.latest.index + 1,
        timestamp=time.time(),
        # Fresh list: the block must never share the mempool's list.
        transactions=[coinbase, *included],
        prev_hash=chain.latest_hash,
        difficulty=difficulty,
    )
    while not block.is_valid_proof():
        block.nonce += 1
    chain.add_block(block)

    # Only the mined transactions leave the mempool; dropped ones stay.
    mempool.replace(remaining)

    chain.save(get_data_dir() / "chain.json")
    mempool.save()
    return block


# --- CLI ---


class _CliParser(argparse.ArgumentParser):
    """Argument parser reporting usage errors in the CLI's error style."""

    def error(self, message):
        self.print_usage(sys.stderr)
        print(f"Lỗi: {message}", file=sys.stderr)
        raise SystemExit(1)


def _cmd_wallet_new(args) -> int:
    store = WalletStore(get_data_dir() / "wallets.json")
    wallet = store.new()
    print(f"Đã tạo ví mới: {wallet['address']}")
    return 0


def _cmd_wallet_list(args) -> int:
    store = WalletStore(get_data_dir() / "wallets.json")
    wallets = store.list()
    if not wallets:
        print("Chưa có ví nào.")
        return 0
    for wallet in wallets:
        print(wallet["address"])
    return 0


def _cmd_send(args) -> int:
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    store = WalletStore(get_data_dir() / "wallets.json")
    mempool = Mempool.load(get_data_dir() / "mempool.json")
    wallet = store.get(args.src)
    if wallet is None:
        raise ValueError(f"Không tìm thấy ví của người gửi {args.src}.")
    tx = build_transaction(wallet, args.dst, args.amount, args.fee)
    error = validate_tx(tx, chain, store, mempool.ids())
    if error is not None:
        raise ValueError(error)
    # validate_tx only sees the confirmed balance; a sender's pending
    # spends must be accounted for here, otherwise two ordinary sends
    # could jointly overspend the wallet (aggregate-overspend guard).
    confirmed = confirmed_balance(args.src, chain)
    pending = 0
    for ptx in mempool.list():
        if ptx.get("from") != args.src:
            continue
        amount = ptx.get("amount")
        fee = ptx.get("fee")
        if (
            isinstance(amount, int)
            and not isinstance(amount, bool)
            and isinstance(fee, int)
            and not isinstance(fee, bool)
        ):
            pending += amount + fee
    available = confirmed - pending
    if available < args.amount + args.fee:
        raise ValueError(
            f"Số dư khả dụng không đủ: hiện có {available} "
            f"(đã xác nhận {confirmed}, đang chờ {pending}), "
            f"cần {args.amount + args.fee} (gồm phí)."
        )
    mempool.add(tx)
    mempool.save()
    print(
        f"Đã gửi {args.amount} {TICKER} từ {args.src} đến {args.dst} "
        f"(phí {args.fee} {TICKER})."
    )
    print(f"Giao dịch đang chờ trong mempool, mã: {tx['tx_id']}")
    return 0


def _cmd_mine(args) -> int:
    if not _ADDRESS_RE.fullmatch(args.address):
        raise ValueError("Địa chỉ nhận thưởng không hợp lệ.")
    # Chain.save does not create the data directory; do it before saving.
    get_data_dir().mkdir(parents=True, exist_ok=True)
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    store = WalletStore(get_data_dir() / "wallets.json")
    mempool = Mempool.load(get_data_dir() / "mempool.json")
    block = mine_block(
        chain, store, mempool, args.address, difficulty=args.difficulty
    )
    coinbase = block.transactions[0]
    print(
        f"Đã đào khối #{block.index} (độ khó {block.difficulty}, "
        f"{len(block.transactions)} giao dịch)."
    )
    print(f"Phần thưởng: {coinbase['amount']} {TICKER} cho {args.address}.")
    print(f"Mã khối: {block.compute_hash()}")
    return 0


def _cmd_balance(args) -> int:
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    balance = confirmed_balance(args.address, chain)
    print(f"Số dư: {balance} {TICKER}")
    return 0


def _cmd_txs(args) -> int:
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    address = args.address
    found = False
    for tx in all_transactions(chain):
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(tx["timestamp"]))
        if tx["from"] == address:
            print(
                f"- {when} | gửi {tx['amount']} {TICKER} đến {tx['to']} "
                f"| phí {tx['fee']} | mã {tx['tx_id']}"
            )
            found = True
        elif tx["to"] == address:
            print(
                f"- {when} | nhận {tx['amount']} {TICKER} từ {tx['from']} "
                f"| phí {tx['fee']} | mã {tx['tx_id']}"
            )
            found = True
    if not found:
        print("Chưa có giao dịch nào.")
    return 0


def _cmd_chain(args) -> int:
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    blocks = chain.blocks
    if args.limit is not None:
        if args.limit < 1:
            raise ValueError("--limit phải là số nguyên từ 1 trở lên.")
        blocks = blocks[-args.limit:]
    for block in blocks:
        when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(block.timestamp))
        print(
            f"Khối #{block.index} | hash: {block.compute_hash()} "
            f"| nonce: {block.nonce} | độ khó: {block.difficulty} "
            f"| {len(block.transactions)} giao dịch | {when}"
        )
    return 0


def _cmd_status(args) -> int:
    chain = Chain.load_or_create(get_data_dir() / "chain.json")
    store = WalletStore(get_data_dir() / "wallets.json")
    mempool = Mempool.load(get_data_dir() / "mempool.json")
    txs = all_transactions(chain)
    # Supply counts reward-only issuance. A coinbase pays reward + the
    # block's fees, but fees are transfers of existing money (sender ->
    # miner), not new creation, so subtract them to reconcile with the
    # sum of confirmed balances.
    coinbase_total = sum(
        tx["amount"] for tx in txs if tx["from"] == "system"
    )
    fees_total = sum(
        tx["fee"] for tx in txs if tx["from"] != "system"
    )
    supply = coinbase_total - fees_total
    print(f"Chiều cao (height): {len(chain.blocks) - 1}")
    print(f"Tổng cung (supply): {supply} {TICKER}")
    print(f"Độ khó mới nhất (difficulty): {chain.latest.difficulty}")
    print(f"Giao dịch chờ (mempool): {len(mempool.list())}")
    print(f"Số ví (wallets): {len(store.list())}")
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = _CliParser(
        description=f"{DISPLAY_NAME} ({TICKER}) — đồng tiền ảo mô phỏng."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    wallet_parser = sub.add_parser("wallet", help="Quản lý ví")
    wallet_sub = wallet_parser.add_subparsers(dest="wallet_command", required=True)
    wallet_sub.add_parser("new", help="Tạo ví mới").set_defaults(
        func=_cmd_wallet_new
    )
    wallet_sub.add_parser("list", help="Liệt kê các ví").set_defaults(
        func=_cmd_wallet_list
    )

    send_parser = sub.add_parser("send", help="Gửi coin (vào mempool chờ đào)")
    send_parser.add_argument("src", metavar="from", help="Địa chỉ ví gửi")
    send_parser.add_argument("dst", metavar="to", help="Địa chỉ ví nhận")
    send_parser.add_argument(
        "amount", metavar="amount", type=int, help="Số lượng gửi (số nguyên >= 1)"
    )
    send_parser.add_argument(
        "--fee", type=int, default=0, help="Phí giao dịch (mặc định 0)"
    )
    send_parser.set_defaults(func=_cmd_send)

    mine_parser = sub.add_parser("mine", help="Đào khối mới nhận thưởng")
    mine_parser.add_argument(
        "address", metavar="address", help="Địa chỉ nhận phần thưởng"
    )
    mine_parser.add_argument(
        "--difficulty",
        type=int,
        default=None,
        help="Độ khó PoW (mặc định: NHUYBOT_DIFFICULTY hoặc 4)",
    )
    mine_parser.set_defaults(func=_cmd_mine)

    balance_parser = sub.add_parser("balance", help="Xem số dư của một địa chỉ")
    balance_parser.add_argument(
        "address", metavar="address", help="Địa chỉ cần xem số dư"
    )
    balance_parser.set_defaults(func=_cmd_balance)

    txs_parser = sub.add_parser("txs", help="Xem lịch sử giao dịch của một địa chỉ")
    txs_parser.add_argument(
        "address", metavar="address", help="Địa chỉ cần xem"
    )
    txs_parser.set_defaults(func=_cmd_txs)

    chain_parser = sub.add_parser("chain", help="Xem các khối đã đào")
    chain_parser.add_argument(
        "--limit",
        type=int,
        default=None,
        metavar="N",
        help="Chỉ hiện N khối gần nhất",
    )
    chain_parser.set_defaults(func=_cmd_chain)

    status_parser = sub.add_parser("status", help="Xem trạng thái mạng")
    status_parser.set_defaults(func=_cmd_status)

    return parser


def main(argv=None) -> int:
    parser = _build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        # --help exits 0; usage errors exit 1 via _CliParser.error().
        return exc.code if isinstance(exc.code, int) else 1
    try:
        return args.func(args)
    except Exception as exc:
        # Corrupt data files and bad input degrade to a clear message —
        # never a traceback.
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
