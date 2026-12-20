# SDD process summary — nhuybot (2026-12-20)

Compact record of the subagent-driven-development run. The SDD workspace
(.superpowers/sdd/) was deleted after completion per process — git is the record.

## Final state

- Branch `main` (promoted from `feat/nhuybot`), suite green: 48/48 tests
  (`python3 tests/test_nhuybot.py -v`, Python 3.9.6, stdlib only).
- Plan: `docs/superpowers/plans/2026-12-20-nhuybot.md`
- Spec (binding authority): `docs/superpowers/specs/2026-12-20-nhuybot-design.md`

## Review history (one line each)

- Task 1 (Block/PoW/Chain): review clean — 5 minors parked.
- Task 2 (wallets/signatures): review clean — 5 minors parked.
- Task 3 (transactions/mempool): 1 Important (tx_id outside signature → replay
  vector) → fix round 1 → re-review ADDRESSED; 3 minors parked.
- Task 4 (mining/CLI): review clean — 6 minors parked.
- Task 5 (README/e2e): review clean — 2 minors (1 fixed in wave, 1 verified).
- Whole-branch final review: "Ready to merge: With fixes" — C1 Critical
  (aggregate overspend → negative balance) + M1-M6 + README newline → ONE fix
  wave (commit 2549f38, 48/48 tests) → scoped re-review: ALL findings
  ADDRESSED, both interpretation notes acceptable, no new breakage.

## Rulings (in order, with cost if wrong)

1. Feature branch instead of git worktree (fresh repo, no commit to branch
   from) — cost if wrong: negligible (local-only repo).
2. Subagents inherited the session model (dispatch tool has no per-dispatch
   model pinning) — cost: cost/speed optimization only.
3. Pre-flight T4: `mine_block` passes an empty mempool-ids set to
   `validate_tx` (mempool double-spend check redundant at mine time) — cost if
   wrong: none observable; confirmed in Task 4 review.
4. Pre-flight T5: e2e sequence defect patched (mine before send) — docs only;
   e2e green.
5. Task 3 Important (tx_id outside signed payload): VALID — fixed by
   recomputing tx_id from the signed payload; `validate_tx` pinned signature
   kept — cost if wrong: negligible (one extra check); re-review ADDRESSED.
6. Task 4 minor #1: KEEP invalid mempool txs (balance-invalid txs can become
   valid after more mining) — cost if wrong: mempool clutter only.
7. Final C1 (aggregate overspend): fixed at `_cmd_send` (pending-aware
   availability) + `mine_block` (per-sender cumulative cap) layers;
   `validate_tx` signature unchanged — cost if wrong: narrow change, tests pin
   the invariant; re-review ADDRESSED (4 tests incl. reviewer's exact repro).
8. Final M1 (supply over-counted fees): supply = reward-only issuance (sum
   coinbase − cumulative fees), reconciled with sum of balances; README
   updated — cost if wrong: display metric only; re-review ADDRESSED.
9. Final M3 (corrupt-data messages): narrow scope — entry-shape validation in
   load paths, friendly Vietnamese messages, cross-command consistency; no
   broad refactor — cost if wrong: polish deferred; re-review ADDRESSED.

Plus 2 controller resolutions (Task 4 ⚠️ items): cross-task internals treated
as verified by their own task gates + Task 4 integration tests; diff package
verified complete (line-count mismatch was reviewer's approximate counting).

## Standing minors after everything (triaged KEEP — documented behavior)

- index-mismatch branch in `Chain.add_block` untested (code verified by
  reviewer; later multi-block tests exercise the path).
- amount<1 / fee<0 / bool-amount rejections untested (guards exist and are
  correct; tests are nice-to-have).
- Unbounded PoW loop, no progress feedback (spec-literal brute-force; fast at
  default difficulty 4).
- argparse usage errors keep English detail after the `Lỗi:` prefix (contract
  met: Lỗi: + exit 1 + stderr).
- Invalid mempool txs persist until they become valid (intentional, ruling 6).
- `Chain.load` does not fully validate block field types beyond the
  transactions-is-list guard (catch-all prevents tracebacks).
- Plaintext private keys in wallets.json (documented README limitation, by
  design for a local toy).
