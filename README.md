# NhuyBot (NHU)

**NhuyBot** (tên coin: `nhuybot`, mã ticker: `NHU`) là một đồng tiền ảo **mô phỏng**
viết bằng Python — chạy được ngay trên máy của bạn, không cần cài đặt gì thêm.
Dự án mô phỏng cách một blockchain hoạt động: tạo ví, đào coin theo cơ chế
Proof-of-Work, gửi/nhận coin kèm phí giao dịch, mempool chờ đào, và CLI để xem
chuỗi khối cũng như trạng thái "mạng".

Toàn bộ dự án chỉ gồm **một file** `nhuybot.py` (stdlib thuần) và bộ test
`tests/test_nhuybot.py`. Mục tiêu: vui + học cách blockchain vận hành.

> ⚠️ Đây là dự án mô phỏng phục vụ học tập. Đồng NHU **không có giá trị thực tế**
> và không phải là crypto thật. Xem mục [Giới hạn](#giới-hạn) để biết chi tiết.

## Yêu cầu

- **Python 3.9 trở lên** (đã kiểm thử trên 3.9.6).
- **Không có dependency**: chỉ dùng thư viện chuẩn (`hashlib`, `hmac`, `json`,
  `secrets`, `argparse`, ...). Không cần `pip install` gì cả.

## Bắt đầu nhanh

Chạy trực tiếp từ thư mục dự án:

```bash
# 1. Tạo hai ví (ví A và ví B)
python3 nhuybot.py wallet new
# Đã tạo ví mới: NHUa1b2c3d4e5f6   <- ví A
python3 nhuybot.py wallet new
# Đã tạo ví mới: NHU9876543210ab   <- ví B

# 2. Liệt kê ví
python3 nhuybot.py wallet list

# 3. Ví A đào khối đầu tiên -> nhận thưởng 50 NHU
python3 nhuybot.py mine NHUa1b2c3d4e5f6
# Đã đào khối #1 (độ khó 4, 1 giao dịch).
# Phần thưởng: 50 NHU cho NHUa1b2c3d4e5f6.

# 4. A gửi 10 NHU cho B (giao dịch vào mempool, chờ được đào vào khối)
python3 nhuybot.py send NHUa1b2c3d4e5f6 NHU9876543210ab 10
# Đã gửi 10 NHU từ NHUa1b2c3d4e5f6 đến NHU9876543210ab (phí 0 NHU).
# Giao dịch đang chờ trong mempool, mã: 3d64c2a3...

# 5. B đào khối thứ hai -> khối này chứa giao dịch trên, B nhận thưởng
python3 nhuybot.py mine NHU9876543210ab

# 6. Kiểm tra số dư
python3 nhuybot.py balance NHUa1b2c3d4e5f6   # Số dư: 40 NHU  (50 - 10)
python3 nhuybot.py balance NHU9876543210ab   # Số dư: 60 NHU  (50 + 10)

# 7. Xem chuỗi khối và trạng thái
python3 nhuybot.py chain
python3 nhuybot.py status
```

Lưu ý về số dư: lệnh `balance` chỉ tính **số dư đã xác nhận** — tức là các giao
dịch đã được đào vào chuỗi. Giao dịch đang chờ trong mempool chưa làm thay đổi
số dư cho đến khi được đào vào một khối.

## Các lệnh

| Lệnh | Mô tả |
|---|---|
| `wallet new` | Tạo ví mới (khoá bí mật ngẫu nhiên 32 byte), in ra địa chỉ |
| `wallet list` | Liệt kê tất cả ví đã tạo |
| `send <từ> <đến> <số_lượng> [--fee N]` | Gửi `số_lượng` NHU (số nguyên ≥ 1); giao dịch vào mempool chờ đào. Phí mặc định 0 |
| `mine <địa_chỉ> [--difficulty N]` | Đào khối mới; phần thưởng 50 NHU + tổng phí các giao dịch trong khối trả về `địa_chỉ` |
| `balance <địa_chỉ>` | Xem số dư đã xác nhận của một địa chỉ |
| `txs <địa_chỉ>` | Xem lịch sử giao dịch (nhận/gửi) của một địa chỉ |
| `chain [--limit N]` | Xem các khối đã đào; `--limit N` chỉ hiện N khối gần nhất |
| `status` | Trạng thái: chiều cao chuỗi, tổng cung, độ khó, số giao dịch chờ, số ví |

Mọi lỗi (địa chỉ sai, số dư không đủ, file dữ liệu hỏng...) đều in thông báo
rõ ràng (`Lỗi: <thông báo>` ra stderr) và thoát với mã 1 — không bao giờ ném
traceback.

### Biến môi trường

| Biến | Ý nghĩa |
|---|---|
| `NHUYBOT_HOME` | Thư mục chứa dữ liệu (mặc định: `data/` ngay cạnh `nhuybot.py`) |
| `NHUYBOT_DIFFICULTY` | Độ khó PoW mặc định (bị ghi đè bởi cờ `--difficulty`; mặc định 4) |

## Cách hoạt động

### Proof-of-Work và đào khối

Mỗi khối có một trường `nonce`. Máy đào sẽ dò liên tục các giá trị `nonce` cho
đến khi hash SHA-256 của toàn bộ nội dung khối bắt đầu bằng **4 số 0** (độ khó
mặc định; chỉnh qua `--difficulty` hoặc `NHUYBOT_DIFFICULTY`). Khối chỉ được
thêm vào chuỗi khi thoả điều kiện này, và chuỗi từ chối khối có `prev_hash`
sai hoặc sai thứ tự. Khối đầu tiên (genesis) là khối cố định, không có thưởng.

### Phần thưởng khối và phí giao dịch

- **Phần thưởng khối: 50 NHU cố định** (v1 không halving), cộng thêm **tổng phí
  của tất cả giao dịch** trong khối.
- Phần thưởng được trả về ví của người đào qua một giao dịch "coinbase" đặc
  biệt (`from: "system"`).
- Người gửi trả `số_lượng + phí`; toàn bộ phí trong khối thuộc về người đào.
- **Tổng cung (supply)** trong lệnh `status` chỉ tính lượng NHU phát hành mới
  (tổng phần thưởng khối). Phí giao dịch là chuyển đổi số dư có sẵn giữa các
  ví, không tạo thêm coin, nên không được tính vào supply.
- Khi đào, mỗi giao dịch trong mempool được kiểm tra lại (địa chỉ, chữ ký, số
  dư, trùng lặp); giao dịch không hợp lệ bị loại kèm cảnh báo, việc đào vẫn
  tiếp tục với các giao dịch còn lại.

### Số dư

Số dư của một địa chỉ = tổng các khoản **nhận được** trừ tổng các khoản
**đã gửi** (cộng phí), tính trên các giao dịch đã nằm trong chuỗi. Giao dịch
chờ trong mempool chưa được tính.

## Dữ liệu lưu ở đâu

Toàn bộ trạng thái là file JSON, lưu trong thư mục dữ liệu:

- Mặc định: thư mục `data/` ngay dưới thư mục chứa `nhuybot.py`.
- Hoặc chỉ định bằng biến môi trường `NHUYBOT_HOME`.

Bên trong có ba file:

| File | Nội dung |
|---|---|
| `chain.json` | Chuỗi khối (`{"blocks": [...]}`) |
| `wallets.json` | Danh sách ví (kèm khoá bí mật — xem mục Giới hạn) |
| `mempool.json` | Các giao dịch đang chờ đào |

Xoá thư mục dữ liệu là đặt lại mọi thứ về trạng thái ban đầu (genesis).

## Chạy test

```bash
python3 tests/test_nhuybot.py -v
```

Bộ test dùng `unittest` của stdlib (31 test), luôn trỏ dữ liệu vào thư mục tạm
nên không đụng tới `data/` thật. Chạy được từ thư mục gốc dự án.

## Giới hạn

Dự án này là **mô phỏng**, không phải hệ thống tiền mã hoá thật. Các điểm cần
nói thẳng:

- **Chữ ký "đồ chơi", không phải mật mã thật**: giao dịch được ký bằng
  HMAC-SHA256 với chính khoá bí mật làm khoá HMAC, và được xác thực bằng cách
  tính lại HMAC bằng khoá bí mật lưu trong kho ví cục bộ. Đây không phải
  chữ ký public-key thật (ECDSA/Ed25519): "public key" chỉ là hash của khoá bí
  mật, và bất kỳ ai nắm khoá bí mật đều có thể ký. Scheme này chỉ tồn tại để có
  một tín hiệu kiểm soát quyền sở hữu trong mô phỏng.
- **Mô phỏng một node địa phương**: không có mạng P2P, không có giao tiếp
  ngang hàng, không có đồng thuận giữa các node. Mọi lệnh CLI đều chia sẻ
  chung một thư mục dữ liệu trên cùng một máy.
- **Số lượng là số nguyên**: NHU không chia nhỏ được (`amount` ≥ 1, `fee` ≥ 0,
  không có phân/thập phân).
- **Khoá bí mật lưu dạng plain-text** trong `wallets.json` — ai đọc được file
  là kiểm soát được ví.
- **Đồng NHU không có giá trị thực tế**: không thể quy đổi, không giao dịch ở
  bất kỳ đâu; chỉ tồn tại trong dự án mô phỏng này.
- Phần thưởng cố định 50 NHU, không halving; độ khó mặc định thấp nên việc
  "đào" gần như tức thì, không tốn tài nguyên như PoW thật.
