# Bài thực hành A02 (ORWA)

Bài làm được viết bằng Python 3.11 thuần (chỉ dùng thư viện chuẩn, không cần cài thêm package ngoài). Toàn bộ dữ liệu đầu vào, kết quả đầu ra, mã nguồn cho v1/v2 và bộ test đều nằm trong repo này.

## 1. Cấu trúc thư mục

```text
.
├── clean.csv                     # [Bài 1] 20 đơn hợp lệ (order_id, customer_id, revenue_vnd)
├── excluded.csv                  # [Bài 1] 30 dòng bị loại (row, order_id, reason)
├── summary.json                  # [Bài 1] valid_orders, revenue_vnd, revenue_by_customer
├── checkout_v1.py                # [Bài 2] CLI phiên bản v1 (nhận file JSON hoặc stdin)
├── checkout_v2.py                # [Bài 3] CLI phiên bản v2 (nhận file JSON hoặc stdin, thêm eligible)
├── README.md
├── data/                         # Bản sao dữ liệu gốc của đề để chạy độc lập
│   ├── orders.csv
│   ├── report.txt
│   ├── sample_v1.json
│   └── sample_v2.json
├── src/
│   ├── __init__.py
│   ├── clean_orders.py           # Code xử lý Bài 1 + hàm đối chiếu số liệu (--verify)
│   └── pricing_core.py           # Logic validate và tính tiền dùng chung cho v1 & v2
├── results/                      # Output chạy thực tế từ checkout_v1.py và checkout_v2.py
│   ├── sample_v1_output.json
│   ├── sample_v2_output.json
│   ├── edge_cases_v1_input.json
│   ├── edge_cases_v1_output.json
│   ├── edge_cases_v2_input.json
│   └── edge_cases_v2_output.json
└── tests/                        # Bộ test tự động (chạy bằng unittest hoặc pytest)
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

Môi trường chạy: Python 3.11+ (mình chạy và kiểm tra trên Python 3.11.9).

## 2. Cách chạy

Mở terminal tại thư mục gốc của repo (nếu chạy từ thư mục khác vẫn chạy bình thường vì `checkout_v1.py` và `checkout_v2.py` đã tự thêm đường dẫn gốc vào `sys.path`).

**Bài 1 — Làm sạch `orders.csv` và chạy đối chiếu:**

```bash
python src/clean_orders.py --input data/orders.csv --output-dir . --verify
```

**Bài 2 — Chạy `v1` (`checkout_v1.py`):**

```bash
# Đọc từ file
python checkout_v1.py data/sample_v1.json

# Đọc từ stdin (bash)
cat data/sample_v1.json | python checkout_v1.py

# Đọc từ stdin (PowerShell)
Get-Content data/sample_v1.json -Raw | python checkout_v1.py
```

**Bài 3 — Chạy `v2` (`checkout_v2.py`):**

```bash
# Đọc từ file
python checkout_v2.py data/sample_v2.json

# Đọc từ stdin (bash)
cat data/sample_v2.json | python checkout_v2.py

# Đọc từ stdin (PowerShell)
Get-Content data/sample_v2.json -Raw | python checkout_v2.py
```

**Chạy kiểm thử tự động:**

```bash
# Dùng unittest có sẵn của Python
python -m unittest discover -s tests -v

# Hoặc pytest (nếu có sẵn)
python -m pytest -v
```

---

## 3. Bài 1 — Kiểm tra và sửa báo cáo

### Kết quả sau khi làm sạch

File `orders.csv` có 50 dòng dữ liệu (dòng 1 là header). Sau khi lọc theo đúng thứ tự dòng và thứ tự ưu tiên loại trừ (`DUPLICATE` > `STATUS` > `MISSING_AMOUNT` > `NEGATIVE_AMOUNT` > `CURRENCY`), kết quả thu được:

- Đơn hợp lệ (`clean.csv` / `summary.json`): 20 đơn
- Dòng bị loại (`excluded.csv`): 30 dòng, gồm:
  - `STATUS`: 22 dòng (8 `PENDING`, 7 `REFUNDED`, 7 `CANCELLED`)
  - `DUPLICATE`: 5 dòng (dòng 26 `O006`, dòng 38 `O012`, dòng 41 `O030`, dòng 45 `O001`, dòng 47 `O002`)
  - `MISSING_AMOUNT`: 1 dòng (dòng 21 `O012`)
  - `NEGATIVE_AMOUNT`: 1 dòng (dòng 28 `O018`, `amount = -100`)
  - `CURRENCY`: 1 dòng (dòng 48 `O024`, `200 EUR`)
- Tổng doanh thu hợp lệ (`revenue_vnd`): **9,672,400 VND**

Một vài điểm cần chú ý trong dữ liệu:
- Đơn `O030` ở dòng 4 (`C03`, `0 VND`) là hợp lệ nên vẫn được giữ lại (`valid_orders = 20`); bản trùng của nó ở dòng 41 bị loại với lý do `DUPLICATE`.
- Đơn `O012` ở dòng 21 bị thiếu `amount` nên nhận lý do `MISSING_AMOUNT`, còn dòng 38 lặp lại chính `O012` thì bị loại với lý do `DUPLICATE` vì quy tắc kiểm tra trùng được ưu tiên trước.
- Đơn `O006` ở dòng 23 (`C07`, `22 USD`) được quy đổi theo tỷ giá `1 USD = 24,200 VND` thành `532,400 VND`.

### Sai sót trong `report.txt`

Báo cáo nháp ghi: *"số dòng = 50; doanh thu = 22,150,144 VND (cộng trực tiếp cột amount)"*. Con số này sai ở 5 điểm:

1. **Cộng cả đơn chưa hoàn thành hoặc đã hoàn/hủy:** 22 đơn `PENDING`, `CANCELLED`, `REFUNDED` vẫn được cộng vào doanh thu (`11,820,000`).
2. **Không loại đơn trùng:** 5 dòng trùng lặp bị cộng đúp (`1,190,000 VND` + `22` của đơn USD).
3. **Cộng lẫn các loại tiền tệ:** `22 USD` và `200 EUR` bị cộng thẳng vào tiền VND mà không quy đổi hay lọc bỏ. Có thể thấy ngay phần đuôi lẻ `144` trong `22,150,144` chính là kết quả của `22 + 22 + 200 - 100 = +144`.
4. **Không loại số tiền âm:** Cộng cả dòng `O018` có giá trị `-100 VND`.
5. **Nhầm số dòng CSV thành số đơn hợp lệ:** Báo cáo đếm 50 dòng thô trong khi chỉ có 20 đơn đủ điều kiện (kể cả dòng 21 bị trống `amount`).

Bảng đối chiếu chênh lệch từ báo cáo nháp sang doanh thu đúng:

| Hạng mục | Số dòng | Giá trị |
| :--- | ---: | ---: |
| Tổng cộng trực tiếp cột `amount` (`report.txt`) | 50 | `22,150,144` |
| Trừ đơn sai trạng thái (`STATUS`) | -22 | `-11,820,000` |
| Trừ đơn trùng lặp (`DUPLICATE`: `1,190,000` + `22` raw USD) | -5 | `-1,190,022` |
| Trừ dòng thiếu số tiền (`MISSING_AMOUNT`) | -1 | `0` |
| Trừ dòng số âm (`NEGATIVE_AMOUNT`: trừ `-100` tức cộng bù `100`) | -1 | `+100` |
| Trừ ngoại tệ không hỗ trợ (`CURRENCY`: `200` raw EUR) | -1 | `-200` |
| Cộng phần chênh quy đổi `O006` (`22 USD × (24,200 - 1)`) | — | `+532,378` |
| **Doanh thu hợp lệ (`clean.csv` / `summary.json`)** | **20** | **`9,672,400`** |

### Khách hàng có doanh thu cao nhất

| Hạng | Khách hàng | Số đơn hợp lệ | Doanh thu (VND) | Ghi chú |
| :---: | :---: | :---: | ---: | :--- |
| 1 | `C07` | 3 | `2,002,400` | Có đơn `O006 = 22 USD = 532,400 VND` |
| 2 | `C03` | 4 | `1,870,000` | Có đơn `O030 = 0 VND` |
| 3 | `C02` | 4 | `1,860,000` | |
| 4 | `C01` | 3 | `1,210,000` | |
| 5 | `C04` | 2 | `1,130,000` | |
| 6 | `C06` | 2 | `1,060,000` | |
| 7 | `C05` | 2 | `540,000` | |
| **Tổng** | **7 KH** | **20** | **`9,672,400`** | |

Khách hàng có doanh thu cao nhất là **`C07`** (`2,002,400 VND`). Nếu bỏ sót việc đổi tỷ giá đơn `O006` (`22 USD`), doanh thu của `C07` chỉ còn `1,470,022` và sẽ xếp nhầm `C03` lên đầu.

### Có xác định được lợi nhuận và phân bổ ngân sách ưu đãi không?

- **Không thể xác định lợi nhuận:** Bảng `orders.csv` chỉ có doanh thu gộp trên từng đơn (`amount`), chưa có bất kỳ dữ liệu chi phí nào. Khách hàng doanh thu cao như `C07` vẫn có thể lãi rất mỏng hoặc lỗ nếu họ mua sản phẩm biên lợi nhuận thấp, dùng nhiều khuyến mãi, phí giao hàng thực tế cao hoặc hay hoàn/hủy đơn (trong dữ liệu gốc `C07` cũng có đơn `REFUNDED` và `CANCELLED`).
- **Không nên dồn toàn bộ ngân sách ưu đãi cho `C07`:**
  - Người mua giá trị cao có thể vẫn quay lại mua mà không cần khuyến mãi; dồn 100% ngân sách vào một người không đo được hiệu quả gia tăng thực sự (uplift/incrementality).
  - Rủi ro tập trung quá cao và bỏ lỡ cơ hội giữ chân hoặc kích cầu ở các khách hàng sát nút phía sau như `C03` (`1,870,000`), `C02` (`1,860,000`) hay nhóm khách sắp rời bỏ.

### Dữ liệu cần thu thập thêm

- **Để tính lợi nhuận thực:** Giá vốn hàng bán (`COGS`) theo sản phẩm/đơn, chi phí vận chuyển thực trả cho đơn vị giao hàng, chi phí đóng gói/kho vận, phần giảm giá/voucher doanh nghiệp tự chịu, phí cổng thanh toán/sàn, thuế và chi phí xử lý các đơn hoàn/hủy.
- **Để phân bổ ngân sách ưu đãi hợp lý:** Thời gian đặt hàng (`created_at`), tần suất mua hàng để tính RFM và `LTV`, chi phí thu hút khách (`CAC`), biên lợi nhuận theo ngành hàng, và dữ liệu độ nhạy khuyến mãi hoặc kết quả A/B test để xem nhóm khách nào thực sự tăng đơn khi có ưu đãi.

### Cách đối chiếu kết quả

Khi chạy `src/clean_orders.py --verify` (và trong `tests/test_clean_orders.py`), kết quả được kiểm tra qua 4 bước:
1. Kiểm tra đủ số dòng: `20` dòng ở `clean.csv` + `30` dòng ở `excluded.csv` = đúng `50` dòng của `orders.csv`, không trùng `order_id` trong `clean.csv`.
2. Khớp tổng chéo giữa 3 file: tổng `revenue_vnd` trong `clean.csv` = `revenue_vnd` trong `summary.json` = tổng `revenue_by_customer` = `9,672,400`.
3. Kiểm tra cầu nối số học: cộng thô `orders.csv` ra đúng `22,150,144`, trừ phần tiền của 30 dòng bị loại và cộng phần chênh tỷ giá USD (`+532,378`) phải ra đúng `9,672,400`.
4. Soát thủ công các ca dễ nhầm: `O030` (dòng 4 giữ `0`, dòng 41 `DUPLICATE`), `O012` (dòng 21 `MISSING_AMOUNT`, dòng 38 `DUPLICATE`), `O006` (dòng 23 `532,400`, dòng 26 `DUPLICATE`), `O018` (dòng 28 `NEGATIVE_AMOUNT`), `O024` (dòng 48 `CURRENCY`).

---

## 4. Bài 2 & Bài 3 — Thiết kế `v1`, nâng cấp `v2` và kết quả chạy

### Cách tổ chức mã nguồn

Thay vì viết lặp lại toàn bộ logic validate ở hai file, mình gom phần tính toán và kiểm tra đầu vào vào `src/pricing_core.py`, còn `checkout_v1.py` và `checkout_v2.py` đóng vai trò hai CLI gọi chung lõi đó:

- Kiểm tra số nguyên chặt bằng `isinstance(v, int) and not isinstance(v, bool)` (vì trong Python `bool` kế thừa từ `int`, nếu chỉ dùng `isinstance(v, int)` thì `True`/`False` sẽ lọt qua). Từ chối `float`, `str`, `None` và các giá trị ngoài `[0, 1,000,000,000]`.
- Tính mức giảm 10% bằng chia nguyên (`eligible // 10`), tránh dùng số thực như `starter.py` (`total * 0.9`) để không dính sai số dấu phẩy động.
- Duyệt hết toàn bộ mảng JSON đầu vào: gặp phần tử sai thì chỉ trả `{"id": raw_id, "error": "INVALID_INPUT"}` và tiếp tục xử lý các phần tử còn lại.

### Phần đã thay đổi từ `v1` sang `v2`

| Mục | `v1` (`checkout_v1.py`) | `v2` (`checkout_v2.py`) |
| :--- | :--- | :--- |
| Input | `id`, `subtotal`, `shipping` | Thêm trường bắt buộc `eligible` |
| Validate | `subtotal`, `shipping` nguyên trong `[0, 10^9]` | Validate `subtotal`, `shipping` trước, rồi kiểm tra `eligible` nguyên trong `[0, subtotal]` |
| Giảm giá tự động | Xét trên `subtotal` (`subtotal > 440,000` -> `min(subtotal // 10, 75,000)`) | Xét trên `eligible` (`eligible > 440,000` -> `min(eligible // 10, 75,000)`) |
| Miễn phí giao hàng | `subtotal >= 960,000` | Vẫn xét trên `subtotal` đầy đủ (`subtotal >= 960,000`) |
| Tổng thanh toán | `subtotal - automatic_discount - voucher_discount + shipping` | Giữ nguyên theo `subtotal` đầy đủ |

*(Ghi chú: Đề Bài 3 có nhắc đến "trần kết hợp nếu có", nhưng theo đề Bài 2 của mã A02 thì `voucher_discount` luôn bằng `0` nên không có trần kết hợp với voucher — chỉ có mức trần `75,000 VND` của `automatic_discount` tính trên `eligible`.)*

**Kiểm tra không làm hỏng hành vi cũ (`v1`):**
- Về code, `process_order_v1` gọi thẳng cùng hàm `calculate_checkout` với tham số `eligible=subtotal`.
- Trong bộ test (`tests/test_checkout_v2.py`, `tests/test_comprehensive_matrix.py`, `tests/test_adversarial_blackbox.py`), mình test đối chiếu trực tiếp giữa `v1` và `v2` khi `eligible == subtotal` trên cả lưới giá trị biên lẫn 500 đơn ngẫu nhiên chạy qua CLI — output của `checkout_v1.py` và `checkout_v2.py` giống nhau hoàn toàn.

### Kết quả chạy thực tế

Kết quả chạy thực tế đã được lưu sẵn trong thư mục `results/`:

1. **Trên `data/sample_v1.json` (`v1`) và `data/sample_v2.json` (`v2`):**
   - `S1` (`subtotal=0, shipping=30000`) -> `automatic_discount=0, voucher_discount=0, shipping=30000, total=30000`
   - `S2` (`subtotal=1, shipping=30000`) -> `automatic_discount=0, voucher_discount=0, shipping=30000, total=30001`
   - `S3` (`subtotal=439999, shipping=30000`) -> `automatic_discount=0, voucher_discount=0, shipping=30000, total=469999`
2. **Trên tập tình huống biên (`results/edge_cases_v1_output.json` & `results/edge_cases_v2_output.json`):**
   - `B_440000` -> `automatic_discount=0, total=470000`; `B_440001` -> `automatic_discount=44000, total=426001`
   - `B_750000` -> `automatic_discount=75000, total=705000`
   - `B_959999` -> `shipping=30000, total=914999`; `B_960000` -> `shipping=0, total=885000`
   - `V2_ELIG_0_FREESHIP` (`subtotal=1000000, eligible=0, shipping=30000`) -> `automatic_discount=0, shipping=0, total=1000000`
   - `V2_ELIG_600000` (`subtotal=1000000, eligible=600000, shipping=30000`) -> `automatic_discount=60000, shipping=0, total=940000`
   - `V2_SHIP_PAID_DISCOUNT` (`subtotal=959999, eligible=750000, shipping=30000`) -> `automatic_discount=75000, shipping=30000, total=914999`
   - Các input sai (`true`, `500000.0`, `"500000"`, `null`, `-1`, `1000000001`, `eligible > subtotal`, thiếu trường) đều trả `{"id": ..., "error": "INVALID_INPUT"}`.
3. **Kết quả bộ kiểm thử tự động (8 file trong `tests/`):**
   - `python -m unittest discover -s tests -v`: 532/532 tests pass (`27.916s`).
   - `python -m pytest -v`: 532 passed, 140 subtests passed (`18.84s`), bao gồm các test mốc biên, kiểm tra từng dòng trong 50 dòng `orders.csv`, đối chiếu độc lập bằng `decimal.Decimal`, mutation test cho `reconcile()`, fuzzing 500 đơn qua CLI và stress test.

---

## 5. Giả định & Giới hạn

- **Định dạng `amount` trong CSV (Bài 1):** Giả định mọi ô `amount` không rỗng đều là số nguyên (khớp với dữ liệu `orders.csv`). Nếu gặp dữ liệu lạ như chữ hoặc số thập phân, `clean_orders.py` sẽ báo `ValueError` thay vì tự động ép kiểu.
- **Phần tử và trường `id` (Bài 2 & 3):** Đề giả định mỗi phần tử có `id` là chuỗi duy nhất. Code kiểm tra thêm trường hợp phần tử không phải JSON object hoặc `id` bị thiếu/rỗng/không phải chuỗi (trả `INVALID_INPUT` để không làm gãy cả batch), và giả định caller tự đảm bảo `id` không trùng nhau trong mảng đầu vào.
- **Lỗi JSON ở cấp file/luồng:** Nếu file đầu vào hoặc `stdin` không parse được JSON hoặc không phải mảng JSON (`[...]`), CLI sẽ in thông báo lỗi ra `stderr` và thoát với mã lỗi `1`.

---

## 6. Cách sử dụng AI & Kiểm tra kết quả

- **Sử dụng AI:** Mình dùng AI để hỗ trợ phân tích nhanh các ca biên dễ sót, lên khung code sạch cho `v1`/`v2` và viết thêm bộ test đối chiếu. Toàn bộ quy tắc nghiệp vụ, số liệu và code đều được mình đọc lại và kiểm tra trực tiếp trước khi chốt.
- **Cách kiểm tra kết quả:**
  - Với Bài 1, tự cộng đối chiếu lại con số `22,150,144` trong `report.txt` để xác minh rõ từng đồng chênh lệch về `9,672,400`, đồng thời kiểm tra chéo tay các dòng nhạy cảm (`O030`, `O006`, `O012`, `O018`, `O024`).
  - Với Bài 2 & 3, kiểm tra thủ công các mốc biên (`440,000` vs `440,001`, `750,000`, `959,999` vs `960,000`), kiểm thử chạy thật bằng cả file và `stdin`, và dùng bộ test đối chiếu độc lập bằng `Decimal` để đảm bảo logic `v2` không làm sai lệch `v1`.
