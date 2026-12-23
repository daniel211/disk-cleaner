<p align="center"><img src="icon-preview.png" width="128" alt="Disk Cleaner"></p>

# Disk Cleaner

**Tiếng Việt** · [English](README.en.md)

Tiện ích nhỏ chạy cục bộ trên macOS để tìm và xóa các thư mục/tệp tạm mà ứng dụng tự tạo lại được:
cache, output build, gói phụ thuộc đã tải… Hữu ích nhất cho máy lập trình (Xcode, Android, Node, Flutter, Maven…).

- Chỉ cần Python 3.9+ có sẵn trên máy, **không cài thêm thư viện nào**.
- Chạy hoàn toàn trên máy bạn, không gửi dữ liệu đi đâu.
- Không tự xóa gì: bạn quét, xem danh sách, tự chọn rồi xác nhận.
- Giao diện tiếng Việt hoặc tiếng Anh, đổi bằng ô chọn ngôn ngữ ở góc trên bên phải.

> **Lưu ý:** thao tác xóa là **vĩnh viễn** (không qua Thùng rác). Hãy đọc danh sách trước khi xác nhận.
> Phần mềm được cung cấp nguyên trạng, bạn tự chịu trách nhiệm khi sử dụng.

## Cài đặt

```bash
git clone https://github.com/daniel211/disk-cleaner.git
cd disk-cleaner
bash build_app.sh
```

Lệnh trên tạo `~/Applications/Disk Cleaner.app`. Sau đó mở như mọi ứng dụng khác (Spotlight, Launchpad).
App được build ngay trên máy bạn nên không bị Gatekeeper chặn. Chạy lại `build_app.sh` mỗi khi cập nhật mã nguồn.

Không muốn tạo app thì chạy trực tiếp:

```bash
python3 server.py
```

Chỉ quét và in kết quả ra terminal (không giao diện, không xóa gì):

```bash
python3 scanner.py
```

## Sử dụng

1. Mở app — trình duyệt tự mở giao diện tại `127.0.0.1:8765`.
2. Bấm **Quét** (chỉ đọc, khoảng 1–2 phút).
3. Tick các mục muốn dọn, bấm **Xóa vĩnh viễn…** rồi xác nhận.
4. Bấm **Thoát** khi xong. Nếu chỉ đóng tab, app tự tắt sau khoảng 10 phút.

Lần đầu chạy, macOS có thể hỏi quyền truy cập Documents/Desktop/Downloads vì app dò thư mục build của các dự án trong đó.
Nên thoát Xcode, Android Studio… trước khi xóa cache của chúng.

## Tìm những gì

| Nhóm | Ví dụ |
|---|---|
| Cache ứng dụng | `~/Library/Caches/*`, cache của app Electron trong `Application Support` |
| Xcode & Simulator | DerivedData, iOS DeviceSupport, Previews, cache bên trong từng Simulator, Archives*, thiết bị Simulator*, runtime Simulator không dùng* |
| Android & Gradle | `~/.gradle/caches`, wrapper, AVD*, system-images* |
| Trình quản lý gói | npm, yarn, pnpm, Maven `~/.m2`, CocoaPods, pub, cargo, go, `~/.cache/*` |
| Công cụ AI | cache của Claude desktop/Claude Code, Codex, Cursor, Antigravity, Gemini, Copilot; thư mục tạm của các phiên Claude Code (*nếu phiên còn mới), máy ảo của Claude*, gói runtime của Codex*, model Ollama/LM Studio* |
| Trong dự án | `node_modules`, `build`, `dist`, `target`, `.build`, `.dart_tool`, `Pods`, `.gradle`, venv*… |
| Khác | `~/Library/Logs`, Thùng rác* |

`*` = mức **cân nhắc**: tạo lại được nhưng mất dữ liệu bên trong hoặc phải tải lại lâu. Các mục còn lại là **an toàn**.

Thư mục có tên dễ nhầm (`build`, `dist`, `target`, `bin`, `obj`) chỉ được liệt kê khi bên cạnh có tệp
đánh dấu dự án (`build.gradle`, `package.json`, `pom.xml`…) **và** không bị git theo dõi như mã nguồn.

Với iOS Simulator có hai lựa chọn: xóa riêng **cache bên trong** (an toàn — simulator, app và dữ liệu vẫn nguyên)
hoặc xóa **cả simulator** (cân nhắc). Simulator đang chạy thì tiện ích từ chối xóa.

**Runtime Simulator không dùng** (iOS, watchOS… mỗi bản khoảng 7–9 GB): chỉ được liệt kê khi không simulator nào
của runtime đó từng được dùng. Tiện ích xóa bằng `xcrun simctl runtime delete` và kiểm tra lại ngay trước khi xóa;
cần lại thì tải trong Xcode › Settings › Components.

**Thư mục tạm của các phiên Claude Code** (`/private/tmp/claude-<uid>/s/<phiên>/scratchpad`) có thể phình tới hàng chục GB
vì chứa bản build thử. Đây là vị trí duy nhất ngoài thư mục người dùng mà tiện ích được phép dọn, và chỉ xóa nội dung
bên trong. Phiên im hơn 3 ngày được xếp an toàn, phiên mới hơn xếp cân nhắc; thư mục có tệp vừa ghi trong 1 giờ qua
thì tiện ích từ chối xóa.

Với công cụ AI, tiện ích chỉ liệt kê cache và các bản tải về. Lịch sử hội thoại, bộ nhớ (memory), cấu hình và
thông tin đăng nhập (`~/.claude/projects`, `~/.codex/sessions`…) không bao giờ được liệt kê.

Thêm/bớt vị trí quét: sửa `KNOWN` và `PROJECT_RULES` trong `scanner.py`.

## Mô hình bảo mật

Đây là công cụ có quyền xóa tệp, nên giao diện web cục bộ được khóa lại như sau:

- Server chỉ lắng nghe trên `127.0.0.1` và kiểm tra header `Host`/`Origin` (chống DNS rebinding, CSRF).
- Mọi lời gọi `/api/*` cần token ngẫu nhiên sinh mỗi lần chạy. Token **không** nằm trong trang web được phục vụ;
  nó chỉ có trong tệp `~/Library/Application Support/DiskCleaner/open.html` (quyền `0600`) dùng để mở trình duyệt,
  và tệp này bị xóa khi app thoát. Tài khoản khác trên cùng máy không đọc được.
- Trình duyệt chỉ gửi **ID** của mục đã quét, không bao giờ gửi đường dẫn. Trước khi xóa, server kiểm tra lại:
  mục nằm trong thư mục người dùng, không đi qua symlink, không phải thư mục cấp cao như `~/Library/Caches`.
- Không chạy lệnh qua shell; giao diện không dùng `innerHTML`; có CSP `default-src 'none'`.
- Mỗi lần xóa được ghi vào `~/Library/Application Support/DiskCleaner/cleanup.log`.

Giới hạn đã biết: phần mềm chạy với quyền của chính bạn, nên tiến trình khác đang chạy dưới tài khoản của bạn
vốn đã có cùng quyền xóa tệp — công cụ này không bảo vệ trước trường hợp đó.

## Phát triển

- `scanner.py` — quy tắc quét, đo dung lượng, xóa.
- `server.py` — server HTTP cục bộ.
- `i18n.py` — bản dịch tiếng Anh cho chuỗi do server sinh ra (chuỗi của giao diện nằm trong `static/app.js`).
- `static/` — giao diện.
- `build_app.sh` — đóng gói thành `.app`.
- `make_icon.py` — vẽ lại `AppIcon.icns` (cần Pillow): `python3 make_icon.py`, rồi build lại app.

## Giấy phép

[MIT](LICENSE)
