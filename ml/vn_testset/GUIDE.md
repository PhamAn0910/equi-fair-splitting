# Bộ hóa đơn Việt Nam: chụp, che và gán nhãn

Mục tiêu là khoảng 30 ảnh đọc được, chọn ngẫu nhiên từ MC-OCR 2021, chỉ dùng để kiểm tra mô hình, không dùng để huấn luyện. Claude soạn nháp nhãn, bạn đối chiếu từng hóa đơn với ảnh. Không dùng Gemini hay Qwen để soạn nháp, vì đó là các mô hình đang được so sánh.

## Bắt đầu

1. Chép ảnh vào `ml/data/vn/raw/`. Nhận JPG, PNG, WebP và HEIC của iPhone. Git bỏ qua thư mục này.
2. Chạy lệnh sau ở thư mục gốc của repo, trang gán nhãn sẽ tự mở:

   ```bash
   uv run --no-project --with pillow --with pillow-heif python ml/vn_testset/label_tool.py
   ```

3. Với mỗi ảnh: xoay cho đúng chiều, kéo chuột để che thông tin cá nhân, nhập nhãn, rồi lưu.
4. Kiểm tra cả bộ:

   ```bash
   uv run --no-project --with pillow python ml/vn_testset/validate.py
   ```

Phải sửa hết **LỖI**. Với **CẢNH BÁO** thì xem lại ảnh: nếu hóa đơn in đúng như vậy thì giữ nguyên.

Khi lưu, công cụ ghi đè pixel màu đen lên vùng che, xoay ảnh theo EXIF rồi xóa toàn bộ metadata, kể cả vị trí chụp. Ảnh trong `raw/` vẫn là ảnh gốc chưa che, nên đừng gửi thư mục đó cho ai. Xong cả bộ thì có thể xóa ảnh gốc.

## Được dùng ảnh nào

- Ảnh từ MC-OCR 2021. Giấy phép của bộ này chưa rõ, nên không đăng lại ảnh, chỉ ghi nguồn và mã ảnh.
- Hóa đơn của bạn, hoặc của người đã đồng ý cho bạn dùng.
- Không bao giờ dùng ảnh người dùng Equi tải lên, và không lấy ảnh khác trên mạng.
- Mỗi hóa đơn chỉ chụp một ảnh.
- Bỏ qua hóa đơn mà chính bạn không đọc được tên món hoặc giá.

## Nên chụp gì

Cố gắng trộn đều, đừng chỉ chọn ảnh đẹp. Số lượng dưới đây là gợi ý, một hóa đơn có thể thuộc nhiều nhóm.

| Nhóm | Gợi ý |
|---|---|
| Nhà hàng, quán ăn | 20 |
| Cà phê, trà sữa (có topping) | 15 |
| Siêu thị, cửa hàng tiện lợi | 15 |
| Viết tay | ít nhất 8 |
| Mờ, rung, thiếu sáng | ít nhất 8 |
| Nhàu, gấp, giấy in nhiệt bị phai | ít nhất 8 |
| Có giảm giá | ít nhất 10 |

Chụp như khi dùng app thật: bằng điện thoại, thấy đủ hóa đơn từ món đầu đến dòng tổng. Đừng để mặt người, màn hình hay giấy tờ khác lọt vào ảnh.

## Phải che gì

- Tên, số điện thoại, địa chỉ, email của khách, kể cả trên đơn giao hàng. Che luôn tên thu ngân, nhân viên và tài xế.
- Số thẻ (kể cả bốn số cuối), số tài khoản, tên chủ tài khoản, mã giao dịch.
- Mã QR chuyển khoản. Che cả QR và mã tra cứu hóa đơn điện tử, vì chúng có thể mở ra thông tin người mua.
- Mã thành viên, mã tích điểm, và mã vạch chứa các mã đó.
- Mã số thuế cá nhân và số CCCD. Mã số thuế 12 số là số CCCD của chủ hộ kinh doanh. Không chắc thì che.
- Số di động riêng của chủ quán nhỏ.
- Chữ ký.

Có thể để lại tên quán, địa chỉ quán, số tổng đài, ngày giờ. Không che món, số lượng, giá, thuế, giảm giá và tổng. Nếu thông tin cá nhân nằm đè lên các phần này thì bỏ hóa đơn đó.

## Cách gán nhãn

**Tự đọc ảnh và tự gõ.** Không dùng Gemini, Qwen, tính năng quét của Equi hay AI nào khác để điền hộ, vì như vậy bài kiểm tra sẽ thiên vị mô hình đó. Gán nhãn xong cả bộ rồi mới chạy mô hình.

### Món

- **Tên**: chép đúng như in, giữ dấu, chữ hoa và lỗi chính tả. Hóa đơn in không dấu thì gõ không dấu. Tên xuống dòng thì nối bằng một dấu cách. Không chép số thứ tự, mã hàng, mã vạch.
- **Thành tiền**: tiền của cả dòng, **trước giảm giá**. Công cụ tự tính `price` = thành tiền / số lượng. Nếu hóa đơn chỉ in đơn giá thì nhân với số lượng.
- **Số lượng**: hàng cân ghi số lẻ, ví dụ `0,356`. Không in số lượng thì để 1.
- **Topping có giá** là một món riêng. **Topping miễn phí**, ghi chú như "ít đá", và thành phần combo không có giá riêng thì bỏ.
- Món chính được tặng, in thành dòng riêng với giá 0đ: giữ lại, thành tiền là `0`.
- Cùng một món in hai dòng thì nhập hai dòng.

### Số tiền

- `65.000`, `65,000` và `65000` đều là 65000.
- Hóa đơn viết tay ghi `65` hoặc `65k` với nghĩa 65 nghìn: nhập `65k` để lưu thành 65000.

### Phí, thuế, giảm giá

| Ô | Nhập gì |
|---|---|
| Thuế VAT | Tiền VAT in trên hóa đơn, kể cả khi giá món đã gồm VAT. Nhiều mức thuế thì cộng lại. Không in thì để trống, đừng tự tính |
| Phí phục vụ, phụ thu | Phí phục vụ, phụ thu lễ, phí giao hàng, phí đóng gói |
| Tiền tip | Tiền tip in hoặc ghi trên hóa đơn |
| Tổng giảm giá | Cộng giảm giá từng món, giảm cả hóa đơn và voucher giảm giá, ghi **số dương** |
| Tạm tính | Số tạm tính in trên hóa đơn (tiền hàng trước phí và thuế). Không in thì để trống, công cụ lấy tổng các món |

Không nhập tiền khách đưa, tiền thối, làm tròn hay điểm tích lũy. Trả bằng thẻ quà tặng là cách thanh toán, không phải giảm giá.

### Nhãn phụ

- **Mờ** (`blurry`): ảnh mờ, rung, hoặc chữ phai khó đọc.
- **Viết tay** (`handwritten`): tên món hoặc giá viết bằng tay.
- **Có giảm giá** (`discount`): tự bật khi có tiền giảm giá.

### Ví dụ

```text
2  Trà sữa trân châu   45.000   90.000
2  + Pudding            8.000   16.000
   + Ít đá                  0
Tạm tính                       106.000
Giảm 10%                       -10.600
Tổng (đã gồm VAT 7.067)         95.400
```

| Tên món | SL | Thành tiền |
|---|---|---|
| Trà sữa trân châu | 2 | 90.000 |
| Pudding | 2 | 16.000 |

Thuế VAT `7.067`, tổng giảm giá `10.600`, tạm tính `106.000`. Dòng "Ít đá" bị bỏ.
