# Bài thực hành trực tuyến — Mã đề A02 (ORWA)

Gói bài nộp sử dụng **Python 3.11 thuần (chỉ dùng standard library, không cần cài thư viện ngoài)**, triển khai trọn vẹn Bài 1, Bài 2 (`v1`), Bài 3 (`v2`), bộ kiểm thử tự động và kết quả đối chiếu/chạy thực tế.

---

## 1. Cấu trúc thư mục

```text
submission/
├── clean.csv                     # [Bài 1] 20 đơn hàng hợp lệ (order_id, customer_id, revenue_vnd)
├── excluded.csv                  # [Bài 1] 30 dòng bị loại (row, order_id, reason)
├── summary.json                  # [Bài 1] Tổng hợp valid_orders, revenue_vnd, revenue_by_customer
├── checkout_v1.py                # [Bài 2] CLI phiên bản v1 (đọc file hoặc stdin)
├── checkout_v2.py                # [Bài 3] CLI phiên bản v2 (đọc file hoặc stdin, thêm eligible)
├── README.md                     # Tài liệu hướng dẫn, phân tích & báo cáo kết quả
├── data/                         # Bản sao nguyên trạng dữ liệu đề bài để chạy độc lập
│   ├── orders.csv
│   ├── report.txt
│   ├── sample_v1.json
│   └── sample_v2.json
├── src/
│   ├── __init__.py
│   ├── clean_orders.py           # Xử lý Bài 1 + đối chiếu độc lập (--verify)
│   └── pricing_core.py           # Shared Core Engine cho cả v1 và v2
├── results/                      # Kết quả chạy thực tế đã lưu từ CLI
│   ├── sample_v1_output.json
│   ├── sample_v2_output.json
│   ├── edge_cases_v1_input.json
│   ├── edge_cases_v1_output.json
│   ├── edge_cases_v2_input.json
│   └── edge_cases_v2_output.json
└── tests/                        # Bộ kiểm thử tự động (unittest / pytest)
    ├── __init__.py
    ├── test_clean_orders.py
    ├── test_part1_deep.py
    ├── test_checkout_v1.py
    ├── test_pricing_v1_exhaustive.py
    ├── test_checkout_v2.py
    ├── test_pricing_v2_exhaustive.py
    ├── test_adversarial_blackbox.py
    └── test_comprehensive_matrix.py
```

**Yêu cầu môi trường:** Python `3.11+` (đã kiểm thử trên Python `3.11.9`). Không cần `pip install`.

---

## 2. Hướng dẫn chạy

Thực thi các lệnh sau từ thư mục gốc `submission/` (hoặc truyền đường dẫn tương đối/tuyệt đối tới script; các entrypoint đã tự cấu hình `sys.path` nên chạy được từ mọi thư mục).

### Bài 1 — Làm sạch dữ liệu & đối chiếu

```bash
python src/clean_orders.py --input data/orders.csv --output-dir . --verify
```

Lệnh trên tái tạo `clean.csv`, `excluded.csv`, `summary.json` và chạy kiểm tra đối chiếu độc lập toàn bộ bất biến dữ liệu.

### Bài 2 — Phiên bản `v1` (`checkout_v1.py`)

```bash
# Đọc từ file JSON đầu vào
python checkout_v1.py data/sample_v1.json

# Đọc từ stdin (Linux/macOS bash)
cat data/sample_v1.json | python checkout_v1.py

# Đọc từ stdin (Windows PowerShell)
Get-Content data/sample_v1.json -Raw | python checkout_v1.py
```

### Bài 3 — Phiên bản `v2` (`checkout_v2.py`)

```bash
# Đọc từ file JSON đầu vào
python checkout_v2.py data/sample_v2.json

# Đọc từ stdin (Linux/macOS bash)
cat data/sample_v2.json | python checkout_v2.py

# Đọc từ stdin (Windows PowerShell)
Get-Content data/sample_v2.json -Raw | python checkout_v2.py
```

### Chạy bộ kiểm thử tự động

```bash
# Bằng unittest chuẩn của Python (0 dependency)
python -m unittest discover -s tests -v

# Hoặc bằng pytest (nếu đã cài sẵn)
python -m pytest -v
```

---

## 3. Bài 1 — Phân tích dữ liệu & Phản biện báo cáo

### 3.1. Kết quả sau làm sạch

- Tổng số dòng dữ liệu trong `orders.csv` (trừ dòng header số 1): **50 dòng**.
- Số đơn hợp lệ (`clean.csv` / `summary.json`): **`20` đơn**.
- Số dòng bị loại (`excluded.csv`): **`30` dòng**, phân theo đúng thứ tự ưu tiên:
  - `STATUS`: **22 dòng** (`PENDING`: 8, `REFUNDED`: 7, `CANCELLED`: 7)
  - `DUPLICATE`: **5 dòng** (dòng 26 `O006`, dòng 38 `O012`, dòng 41 `O030`, dòng 45 `O001`, dòng 47 `O002`)
  - `MISSING_AMOUNT`: **1 dòng** (dòng 21 `O012`)
  - `NEGATIVE_AMOUNT`: **1 dòng** (dòng 28 `O018`, `amount = -100`)
  - `CURRENCY`: **1 dòng** (dòng 48 `O024`, `200 EUR`)
- Tổng doanh thu thực hợp lệ (`revenue_vnd`): **`9,672,400 VND`**.
- Lưu ý các điểm biên trong dữ liệu:
  - Đơn `O030` (dòng 4, `C03`, `0 VND`) **hợp lệ và được giữ lại** (`valid_orders = 20`); bản sao ở dòng 41 bị loại với lý do `DUPLICATE`.
  - Đơn `O012` ở dòng 21 thiếu `amount` bị loại với `MISSING_AMOUNT`; bản sao ở dòng 38 bị loại với **`DUPLICATE`** (vì ưu tiên `DUPLICATE` đứng trước `MISSING_AMOUNT`).
  - Đơn `O006` (dòng 23, `C07`, `22 USD`) được quy đổi theo tỷ giá `1 USD = 24,200 VND` thành **`532,400 VND`**.

### 3.2. Giải thích sai sót trong báo cáo nháp (`report.txt`)

`report.txt` kết luận: *"số dòng = 50; doanh thu = 22,150,144 VND (cộng trực tiếp cột amount)"*. Báo cáo nháp mắc **5 sai sót nghiêm trọng**:

1. **Không lọc trạng thái đơn (`STATUS`):** Cộng cả 22 đơn `PENDING`, `CANCELLED`, `REFUNDED` (chưa thu tiền hoặc đã hoàn tiền) làm đội doanh thu thêm `11,820,000`.
2. **Không khử trùng lặp (`DUPLICATE`):** Cộng lặp 5 dòng trùng (`O006`, `O012`, `O030`, `O001`, `O002`), đội thêm `1,190,000 VND + 22 USD`.
3. **Không xử lý tiền tệ (`CURRENCY`):** Cộng cơ học `22 USD` và `200 EUR` vào cùng tổng với `VND` mà không quy đổi hoặc loại bỏ ngoại tệ không hỗ trợ. Chính chi tiết `22 + 22 + 200 - 100 = +144` tạo ra phần đuôi lẻ **`...144`** trong con số `22,150,144`.
4. **Không loại số tiền âm (`NEGATIVE_AMOUNT`):** Cộng cả dòng `O018` (`-100 VND`) vào tổng doanh thu.
5. **Đánh đồng dòng dữ liệu thô với đơn hợp lệ:** Đếm 50 dòng CSV thay vì 20 đơn hợp lệ (`MISSING_AMOUNT` ở dòng 21 thậm chí không có giá trị tiền).

**Bảng cầu nối đối chiếu từng đồng từ báo cáo nháp về doanh thu chuẩn:**

| Hạng mục đối chiếu | Số dòng | Giá trị (VND / raw) |
| :--- | ---: | ---: |
| Tổng thô theo `report.txt` (`SUM(amount)`) | 50 | `22,150,144` |
| Trừ các dòng sai trạng thái (`STATUS`) | -22 | `-11,820,000` |
| Trừ các dòng trùng lặp (`DUPLICATE`: `1,190,000` + `22` raw USD) | -5 | `-1,190,022` |
| Trừ dòng thiếu tiền (`MISSING_AMOUNT`) | -1 | `0` |
| Trừ dòng số âm (`NEGATIVE_AMOUNT`, trừ `-100` tức cộng bù `+100`) | -1 | `-(-100) = +100` |
| Trừ dòng ngoại tệ không hỗ trợ (`CURRENCY`: `200` raw EUR) | -1 | `-200` |
| Cộng chênh lệch quy đổi `O006` (`22 USD × (24,200 - 1)`) | — | `+532,378` |
| **Doanh thu thuần hợp lệ (`clean.csv` / `summary.json`)** | **20** | **`9,672,400`** |

### 3.3. Khách hàng có doanh thu cao nhất

| Hạng | Mã KH | Số đơn hợp lệ | Doanh thu (VND) | Ghi chú |
| :---: | :---: | :---: | ---: | :--- |
| **1** | **`C07`** | **3** | **`2,002,400`** | Có đơn `O006 = 22 USD = 532,400 VND` |
| 2 | `C03` | 4 | `1,870,000` | Gồm đơn `O030 = 0 VND` |
| 3 | `C02` | 4 | `1,860,000` | — |
| 4 | `C01` | 3 | `1,210,000` | — |
| 5 | `C04` | 2 | `1,130,000` | — |
| 6 | `C06` | 2 | `1,060,000` | — |
| 7 | `C05` | 2 | `540,000` | — |
| **Tổng** | **7 KH** | **20** | **`9,672,400`** | Khớp `summary.json` |

Khách hàng có doanh thu cao nhất là **`C07`** với **`2,002,400 VND`**. Nếu quên quy đổi đơn `22 USD` (`O006`), `C07` chỉ còn `1,470,022` và sẽ nhận diện nhầm Top 1 sang `C03`.

### 3.4. Có thể xác định lợi nhuận và phân bổ ngân sách ưu đãi hay không?

- **Không thể xác định lợi nhuận:** Dữ liệu hiện tại chỉ có doanh thu gộp đơn hàng (`amount`), hoàn toàn thiếu cấu trúc chi phí. Một khách có doanh thu cao (như `C07`) vẫn có thể có biên lợi nhuận thấp hoặc âm nếu mua nhóm hàng biên mỏng, dùng nhiều voucher/freeship, phí vận chuyển cao hoặc tỷ lệ hoàn/hủy cao (chính `C07` trong tập gốc cũng có các đơn `REFUNDED`/`CANCELLED`).
- **Không nên cấp 100% ngân sách ưu đãi cho `C07`:**
  1. **Sai mục tiêu tối ưu (Incrementality / Uplift):** Khách đã mua đều đặn giá trị cao có thể tiếp tục mua mà không cần khuyến mãi (*always-takers*); dồn toàn bộ ngân sách vào 1 khách tạo hiệu quả gia tăng thấp và làm mòn biên lợi nhuận.
  2. **Rủi ro tập trung & bỏ lỡ tăng trưởng:** Tỷ lệ chi phí/doanh thu sẽ mất cân đối, đồng thời bỏ qua các phân khúc tiềm năng như `C03` (`1,870,000`), `C02` (`1,860,000`) hoặc nhóm khách có nguy cơ rời bỏ (*churn risk*) cần kích thích mua lại.

### 3.5. Dữ liệu cần bổ sung

- **Nhóm dữ liệu để tính lợi nhuận thực (Contribution Margin / Net Profit):**
  - Giá vốn hàng bán (`COGS`) theo từng SKU/đơn hàng.
  - Chi phí vận chuyển thực tế doanh nghiệp chi trả vs phí thu khách, phí đóng gói/kho vận.
  - Chi phí khuyến mãi/voucher đã tài trợ, phí cổng thanh toán, phí sàn (nếu có), thuế.
  - Chi phí xử lý đơn hoàn/hủy (`REFUNDED`, `CANCELLED`).
- **Nhóm dữ liệu để phân bổ ngân sách ưu đãi hiệu quả:**
  - Thời điểm đặt hàng (`created_at`), tần suất mua, độ tuổi tài khoản để tính RFM & `CLV`/`LTV`.
  - Chi phí thu hút khách mới (`CAC`), độ nhạy khuyến mãi (*price/discount elasticity*) hoặc kết quả thử nghiệm `A/B testing` (tính `incremental ROI` / `uplift` theo từng phân khúc khách hàng).

### 3.6. Cách đối chiếu kết quả (Reconciliation)

1. **Bảo toàn số dòng:** `số dòng clean.csv (20) + số dòng excluded.csv (30) == tổng dòng dữ liệu orders.csv (50)`, không có dòng nào bị rớt hoặc đếm lặp.
2. **Bảo toàn tổng & chéo giữa 3 file:** `SUM(clean.csv.revenue_vnd) == summary.json.revenue_vnd == SUM(summary.json.revenue_by_customer) == 9,672,400`; `len(clean.csv) == summary.json.valid_orders == 20`; không còn `order_id` trùng trong `clean.csv`.
3. **Cầu nối số học với báo cáo cũ:** Tái tạo trực tiếp `raw_sum = 22,150,144` và kiểm chứng `raw_sum - excluded_raw_sum + fx_delta == 9,672,400`.
4. **Kiểm tra điểm nóng thủ công (Spot-check):** Xác nhận trực tiếp bằng mắt các dòng biên `O030` (dòng 4 giữ `0`, dòng 41 `DUPLICATE`), `O012` (dòng 21 `MISSING_AMOUNT`, dòng 38 `DUPLICATE`), `O006` (dòng 23 `532,400`, dòng 26 `DUPLICATE`), `O018` (dòng 28 `NEGATIVE_AMOUNT`), `O024` (dòng 48 `CURRENCY`).
5. Toàn bộ kiểm tra trên được tự động hóa trong hàm `reconcile()` khi chạy cờ `--verify` và trong `tests/test_clean_orders.py`.

---

## 4. Bài 2 & Bài 3 — Thiết kế, nâng cấp `v1 → v2` và kết quả thực tế

### 4.1. Kiến trúc hệ thống

- Cả `checkout_v1.py` và `checkout_v2.py` cùng sử dụng chung lõi **`src/pricing_core.py`** (Shared Core Engine):
  - `is_strict_int()` / `is_valid_amount()`: Kiểm tra số nguyên thuần bằng `isinstance(v, int) and not isinstance(v, bool)`, loại bỏ hoàn toàn `bool`, `float` (kể cả `100.0`), `str`, `None`, và ngoài khoảng `[0, 1,000,000,000]`.
  - `extract_valid_id()`: Kiểm tra phần tử là JSON object (`dict`) và có `id` là chuỗi không rỗng.
  - `calculate_checkout(order_id, subtotal, shipping, eligible)`: Tính giảm giá tự động bằng phép chia nguyên (`eligible // 10`, tuyệt đối không dùng số thực để tránh sai số dấu phẩy động), áp trần `75,000 VND`, miễn phí giao hàng trên `subtotal >= 960,000`, `voucher_discount = 0`.
  - `run_cli()`: Đọc mảng JSON từ đường dẫn file hoặc `stdin`, xử lý độc lập từng phần tử (lỗi 1 đơn trả `{"id": raw_id, "error": "INVALID_INPUT"}` và không làm dừng cả mảng).

### 4.2. Giải thích phần thay đổi từ `v1` sang `v2`

| Thành phần | Phiên bản `v1` (`checkout_v1.py`) | Phiên bản `v2` (`checkout_v2.py`) |
| :--- | :--- | :--- |
| **Schema đầu vào** | `id`, `subtotal`, `shipping` | Thêm bắt buộc **`eligible`** |
| **Validation mới** | `subtotal, shipping ∈ [0, 10^9]` (int thuần) | Validate `subtotal, shipping` trước, sau đó kiểm tra `eligible ∈ [0, subtotal]` (int thuần) |
| **Cơ sở tính `automatic_discount`** | `subtotal > 440,000` → `min(subtotal // 10, 75,000)` | **`eligible > 440,000`** → `min(**eligible // 10**, 75,000)` |
| **Cơ sở miễn phí giao hàng** | `subtotal >= 960,000` | **Giữ nguyên trên `subtotal` đầy đủ** (`subtotal >= 960,000`) |
| **Công thức `total`** | `subtotal - automatic_discount - 0 + final_shipping` | **Giữ nguyên trên `subtotal` đầy đủ** |

- **Ghi chú về cụm *"trần kết hợp nếu có"*:** Trong phạm vi đề A02, `voucher_discount` luôn bằng `0` nên không phát sinh trần kết hợp với voucher; trần hiện hành là `75,000 VND` của `automatic_discount` và được áp trên `eligible`.
- **Chứng minh không làm hỏng hành vi cũ (`v1`):**
  - Về mặt cấu trúc, `process_order_v1` chỉ là trường hợp riêng gọi cùng hàm `calculate_checkout(..., eligible=subtotal)`.
  - Trong `tests/test_checkout_v2.py`, test `test_non_regression_equivalence_when_eligible_equals_subtotal` chạy qua ma trận 60 tổ hợp `(subtotal, shipping)` bao phủ mọi mốc biên và khẳng định `process_order_v2({**item, "eligible": item["subtotal"]}) == process_order_v1(item)` trùng khớp 100%.

### 4.3. Kết quả chạy thực tế

- **Trên `data/sample_v1.json` (`v1`) và `data/sample_v2.json` (`v2`)** (lưu tại `results/sample_v1_output.json` & `results/sample_v2_output.json`):
  - `S1` (`subtotal=0, shipping=30000`) → `automatic_discount=0, voucher_discount=0, shipping=30000, total=30000`
  - `S2` (`subtotal=1, shipping=30000`) → `automatic_discount=0, voucher_discount=0, shipping=30000, total=30001`
  - `S3` (`subtotal=439999, shipping=30000`) → `automatic_discount=0, voucher_discount=0, shipping=30000, total=469999`
- **Trên tập tình huống biên mở rộng (`results/edge_cases_v1_output.json` & `results/edge_cases_v2_output.json`):**
  - `B_440000` → `automatic_discount=0, total=470000` | `B_440001` → `automatic_discount=44000, total=426001`
  - `B_750000` → `automatic_discount=75000, total=705000` | `B_959999` → `shipping=30000, total=914999` | `B_960000` → `shipping=0, total=885000`
  - `V2_ELIG_0_FREESHIP` (`subtotal=1000000, eligible=0, shipping=30000`) → `automatic_discount=0, shipping=0, total=1000000`
  - `V2_ELIG_600000` (`subtotal=1000000, eligible=600000, shipping=30000`) → `automatic_discount=60000, shipping=0, total=940000`
  - `V2_SHIP_PAID_DISCOUNT` (`subtotal=959999, eligible=750000, shipping=30000`) → `automatic_discount=75000, shipping=30000, total=914999`
  - Mọi input sai (`bool`, `float`, `string`, `null`, âm, `> 1e9`, `eligible > subtotal`, thiếu trường) đều trả `{"id": ..., "error": "INVALID_INPUT"}`.
- **Kết quả chạy bộ kiểm thử tự động (8 modules):**
  - `python -m unittest discover -s tests -v`: **532/532 tests PASS** trong `27.916s` (0 skipped, 0 errors).
  - `python -m pytest -v`: **532 passed, 140 subtests passed** trong `18.84s` (bao gồm kiểm toán từng dòng trong 50 dòng `orders.csv`, bảng quyết định 40 ca `status × currency × amount`, lưới biên `v1` 70 ca, ma trận 40 ca sai kiểu/miền `v1`, lưới tách `eligible` 108 ca `v2`, 75 ca lỗi & tương đương `v1 == v2`, mutation test trên `reconcile()`, quét 10.000 điểm `Decimal` oracle, fuzzing 500 đơn qua CLI, và stress test 5.000 dòng CSV + 2.000 đơn JSON).

---

## 5. Giả định & Giới hạn (Assumptions & Limitations)

1. **Bài 1 — Tính toàn vẹn định dạng CSV:** Giả định các giá trị `amount` không rỗng trong CSV là chuỗi số nguyên hợp lệ (đúng với toàn bộ 50 dòng trong `orders.csv`); nếu gặp chuỗi không phải số nguyên (như chữ hoặc số thập phân), hệ thống sẽ raise `ValueError` thay vì im lặng ép kiểu sai.
2. **Bài 1 — Khóa khách hàng trống:** Trong `orders.csv`, mọi dòng hợp lệ đều có `customer_id` không rỗng (`C01`–`C07`); hàm xử lý giữ nguyên `customer_id` đã cắt khoảng trắng hai đầu.
3. **Bài 2 & 3 — Cấu trúc phần tử & trường `id`:** Đề quy định mỗi phần tử có `id` là chuỗi duy nhất. Chương trình phòng thủ thêm trường hợp phần tử không phải object (`dict`) hoặc thiếu/`id` không phải chuỗi không rỗng (trả `{"id": raw_id, "error": "INVALID_INPUT"}` để không làm gãy batch), và giả định người gọi đảm bảo tính duy nhất của `id` trong cùng mảng đầu vào.
4. **Bài 2 & 3 — Đầu vào mức file/luồng JSON:** Nếu toàn bộ file hoặc `stdin` không phải JSON hợp lệ hoặc phần tử gốc không phải mảng JSON (`[...]`), CLI ghi thông báo lỗi rõ ràng ra `stderr` và thoát với mã lỗi `1`.

---

## 6. Cách sử dụng AI & Quy trình tự kiểm tra

- **Cách sử dụng AI:** Sử dụng trợ lý AI như công cụ hỗ trợ phân tích đặc tả, rà soát các trường hợp biên ẩn, sinh khung mã nguồn và bộ test tự động. Không copy nguyên trạng kết quả mà luôn tự đọc kiểm tra từng dòng logic nghiệp vụ trước khi chấp nhận.
- **Quy trình tự kiểm tra kết quả:**
  1. **Bài 1:** Chạy kiểm tra độc lập bảo toàn dòng (`20 + 30 = 50`), bảo toàn doanh thu giữa `clean.csv` và `summary.json`, và tái tạo ngược chính xác con số thô `22,150,144` trong `report.txt` để chứng minh không sót/nhầm quy tắc ưu tiên (đặc biệt trên `O030`, `O006`, `O012`, `O018`, `O024`).
  2. **Bài 2 & 3:** Đối chiếu trực tiếp từng phép tính bằng tay trên mọi mốc biên (`440,000` vs `440,001`, `750,000`, `959,999` vs `960,000`), kiểm tra ma trận kiểu sai (`bool` trong Python là lớp con của `int`), chạy kiểm thử qua cả file argument lẫn `stdin`, và chạy Equivalence Test `v2(eligible=subtotal) == v1` để chắc chắn không gây lỗi hồi quy.
