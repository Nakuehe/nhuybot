# NhuyBot (NHU) — Thiết kế đồng tiền ảo mô phỏng

Ngày: 2026-12-20 · Trạng thái: đã duyệt qua chat ngày 2026-12-20

## Ý định

Người dùng muốn một "đồng tiền ảo" tên **nhuybot** chạy được ngay trên máy mình.
Dạng đã chọn: blockchain mô phỏng bằng Python — có ví, đào coin (Proof-of-Work),
gửi/nhận coin, CLI. Mục tiêu: vui + học cách blockchain hoạt động.

## Goals

- Chạy ngay với `python3` (chỉ thư viện chuẩn, không pip cài gì thêm)
- Ví: tạo, liệt kê, số dư
- Đào coin Proof-of-Work, thưởng khối cố định
- Gửi/nhận coin kèm phí giao dịch, mempool
- Xem chuỗi khối và trạng thái mạng
- README tiếng Việt

## Non-goals / anti-goals

- Không phải crypto thật: không mạng P2P, không chữ ký ECDSA/Ed25519 thật,
  không deploy token lên blockchain thật
- Không GUI, không API mạng, không halving trong v1
- Đồng coin không có giá trị thực tế — chỉ tồn tại trong dự án này

## Cách tiếp cận (Approaches)

1. **(Đã chọn)** 1 file `nhuybot.py` + `unittest`, lưu JSON — zero-dependency,
   chạy trên mọi máy có Python 3.9+
2. Dùng thư viện `ecdsa`/`web3.py` — chữ ký/hash "thật" hơn nhưng phải pip cài,
   phức tạp hơn mức cần thiết → loại vì yêu cầu "chạy ngay, không cài gì"
3. Package nhiều module — thừa cho quy mô này; thiết kế đã duyệt "1 file" → loại

## Quyết định kỹ thuật

- Ticker: `NHU`; tên hiển thị: `NhuyBot`; têncoin: `nhuybot`
- Địa chỉ: `NHU` + 12 ký tự hex thường từ `sha256(public_key)` (regex `^NHU[0-9a-f]{12}$`)
- Số lượng: số nguyên (không phân nhỏ); phí giao dịch: số nguyên ≥ 0
- Thưởng khối: 50 NHU cố định + tổng phí các tx trong khối
- Độ khó PoW mặc định: 4 số 0 đầu; chỉnh qua env `NHUYBOT_DIFFICULTY` hoặc `--difficulty`
- Chữ ký (toy, có ghi rõ trong README): HMAC-SHA256(private_key, payload);
  xác thực bằng private key trong wallet store cục bộ — mô phỏng 1 node địa phương
- Dữ liệu: JSON trong `NHUYBOT_HOME` (mặc định `<project>/data`):
  `chain.json`, `wallets.json`, `mempool.json`
- Genesis: khối 0, không thưởng; supply = tổng thưởng khối đã đào
- Tests luôn trỏ `NHUYBOT_HOME` vào thư mục tạm, không đụng dữ liệu thật
- Tương thích Python 3.9 (máy người dùng đang là 3.9.6)

## Điều còn lại cho người code

Hiện thực hóa theo plan: `docs/superpowers/plans/2026-12-20-nhuybot.md`
