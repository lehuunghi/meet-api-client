# Meet API Client cho aaPanel

Bộ cài website Trường học trên VPS riêng. Website chạy lõi Go, lưu dữ liệu học tập vào MySQL/MariaDB trên VPS và nhận cấu hình Live, SFU, máy ghi theo tên miền từ [Meet API](https://meet.a.org.vn/admin). VPS khách cần Ubuntu 24.04 x86_64, aaPanel đang chạy Nginx và MySQL/MariaDB, cùng quyền sudo. Bộ cài cung cấp một website Meet trên mỗi VPS, bên cạnh các website khác do aaPanel quản lý.

## Cài đặt

1. Trỏ DNS về VPS. Trong **aaPanel → Website → Add site**, tạo website **Static** với tên website trùng tên miền, giữ thư mục riêng sẵn có của một site mới và để trống cấu hình URL Rewrite. Chọn không tạo FTP hoặc database. Bật SSL hợp lệ cho tên miền trong aaPanel. Cổng 80 và 443 cần truy cập được từ Internet.
2. Tại **Meet API → Thêm website**, đăng ký cùng tên miền và cấu hình Live cần dùng.
3. Mở **aaPanel → Terminal**, đổi `truong.example.org` thành tên miền đã đăng ký, rồi chạy một dòng sau.

```bash
curl -fSL --proto '=https' --proto-redir '=https' https://github.com/lehuunghi/meet-api-client/releases/latest/download/install.sh -o meet-client-install.sh && sudo bash meet-client-install.sh --domain truong.example.org --attach-aapanel
```

Nếu Terminal đang chạy bằng tài khoản root, có thể bỏ `sudo`. Khi MySQL yêu cầu xác thực, nhập mật khẩu root MySQL từ aaPanel khi bộ cài hỏi. Mật khẩu root chỉ dùng để tạo database và không được lưu vào cấu hình website.

4. Trong **Meet API → Website → Chi tiết → Kết nối website**, dùng **Mã website** đã cấp hoặc bấm **Tạo mã website**. Mở `https://tên-miền/setup` và nhập mã, hoặc bấm **Mở trang khởi tạo** ngay bên cạnh mã. Sau đó tạo trường và mật khẩu quản trị. Mã có hiệu lực 24 giờ, dùng một lần và gắn với đúng website. ID website dùng để nhận diện khi kết nối.

Bộ cài tải gói đã ký, dùng lại Nginx và MySQL/MariaDB của aaPanel, tạo cơ sở dữ liệu riêng và khởi động website qua systemd. Redis của website chỉ nghe trên socket riêng. Nếu chưa có sẵn chương trình Redis, bộ cài dùng gói `redis-tools` của Ubuntu, không tạo thêm dịch vụ Redis dùng cổng công khai. Máy ghi là tùy chọn cấu hình trên Meet API.

Chế độ `--attach-aapanel` dùng tệp URL Rewrite của riêng website để gắn các đường dẫn Meet. SSL, gia hạn chứng chỉ, nhật ký web và thao tác tạm dừng website tiếp tục quản lý trong aaPanel. Giữ lại quy tắc Meet trong **URL Rewrite**. Nếu một lượt cài gặp lỗi sau khi gắn cấu hình, bộ cài phục hồi quy tắc ban đầu để có thể chạy lại. Nếu tên miền đã có nội dung riêng, dùng một website Static mới để cài.

Với tên miền đã trỏ về VPS và chưa có website trong aaPanel, có thể chạy lệnh trên chỉ với `--domain truong.example.org`. Bộ cài tạo cấu hình Nginx và cấp SSL bằng Certbot theo cách cài trước đây. Website kiểu này có thể chưa xuất hiện trong danh sách Website của aaPanel.

## Theo dõi, sao lưu và cập nhật

- Xem trạng thái với `systemctl status meet-site` và nhật ký với `journalctl -u meet-site -n 80`.
- Sau khi gắn, xem tên miền, SSL và nhật ký HTTP ở **aaPanel → Website**. Lõi Go ở `/opt/meet-site` và database `meet_site` được quản lý riêng. Khi gỡ website, thao tác xóa trong aaPanel chỉ xử lý website do panel quản lý. Sao lưu và thu hồi kết nối Meet API trước khi gỡ dịch vụ, tệp ứng dụng và database riêng trên VPS.
- Trong Meet API, cấu hình **Cloudflare SFU**, **Máy ghi và R2 video** và **Sao lưu R2** ở chi tiết website. Vì dữ liệu MySQL nằm trên VPS, dịch vụ sao lưu của VPS đóng gói, mã hóa và gửi dữ liệu lên R2 theo lịch của Meet API. Lưu bản sao khóa `/etc/meet-site/backup-identity.age` riêng để giải mã.
- Trong Meet API, khai báo commit 40 ký tự và URL `install.sh` **của bản phát hành cụ thể**. Sau đó chọn **Cập nhật phiên bản mới nhất** ở website cần nâng cấp. Client xác minh chữ ký, sao lưu SQL và đợi kết thúc buổi Live.
- Với VPS đã cài bản cũ, tải `install.sh` của bản mới và chạy một lần `sudo bash install.sh --refresh-tools` để nhận công cụ phục hồi. Khóa giải mã hiện có vẫn dùng được.
- Nếu cài bị ngắt trước khi hoàn tất, sửa lỗi được báo và chạy lại cùng lệnh cho cùng tên miền.

VPS đồng bộ cấu hình qua Meet API và giữ bản hợp lệ gần nhất. Khi Meet API hỗ trợ cấu hình cục bộ, backend gọi dịch vụ Live trực tiếp bằng khóa của website. Máy ghi và kho video hoạt động với cấu hình trên VPS. Bản sao VPS được mã hóa và giữ lại trên đĩa nếu chưa gửi được. Sau khi Meet API hoạt động lại, dịch vụ sao lưu tự tiếp tục gửi bản đang chờ. Mọi tài khoản Trường học dùng mẫu 03.

## Phục hồi và đổi tên miền

1. Trong **Meet API → Website → Chi tiết → Sao lưu R2**, tạo bản sao cấu hình và yêu cầu bản sao VPS. Tải tệp VPS khi có ngày sao lưu mới. Giữ tệp `backup-identity.age` riêng với bản sao mã hóa. Video nằm trong kho R2 video đã cấp cho website.
2. Khi phục hồi cấu hình Meet API, kết thúc Live, tạm dừng website, rồi chọn **Phục hồi cấu hình** cạnh bản sao JSON. Nếu chuyển sang Worker mới, giữ cùng `SITE_CONFIG_KEY` và nhập tệp JSON đã tải xuống. Đăng ký lại VPS khi chuyển sang máy mới. Máy ghi trung tâm có thể cấp lại trong **Cài đặt**.
3. Khi đổi tên miền, sao lưu trước, thu hồi kết nối VPS cũ trong Meet API và chọn **Đổi tên miền**. Cấu hình DNS của tên miền mới, cài website bằng bộ cài hiện hành và dùng mã website nếu cần khởi tạo. ID website và các bản sao R2 hiện có đi theo tên miền mới.
4. Đặt tệp sao lưu và khóa giải mã trên VPS đích với quyền đọc dành riêng cho quản trị. Kết thúc các buổi Live rồi chạy lệnh sau. Lệnh thay dữ liệu MySQL và cấu hình của website đích, giữ chứng chỉ và kết nối Meet API hiện tại. Công cụ xác minh ID website trước khi ghi và khôi phục dữ liệu cũ nếu quá trình phục hồi lỗi.

```bash
sudo python3 /opt/meet-site/restore.py ./website.tar.gz.age --key ./backup-identity.age --confirm-domain truong-moi.example.org
```

## Phát hành

Workflow **Meet API Client** kiểm tra bộ cài khi push. Dựng bản phát hành trên máy có quyền đọc kho riêng [Meet Server](https://github.com/lehuunghi/meet-server). Mã nguồn lõi được ghim theo `runtime/upstream-commit`. Máy dựng dùng Linux, Node.js 24, Go theo `go.mod`, Python 3, OpenSSL và GitHub CLI.

```bash
tag=v0.1.0
updates=https://github.com/lehuunghi/meet-api-client/releases/download
bash scripts/build-school.sh /duong-dan/meet-server
bash scripts/package-release.sh dist https://meet.a.org.vn "$updates/$tag" /duong-dan/khoa-ky.pem "$updates"
bash -n dist/install.sh
gh release create "$tag" dist/install.sh dist/meet-school-linux-amd64.tar.gz dist/meet-school-linux-amd64.tar.gz.sig \
  --target "$(git rev-parse HEAD)" --generate-notes
```

Giữ cùng một khóa ký qua các bản phát hành để VPS đã cài tiếp tục xác minh được bản cập nhật.

Kiểm tra gói cài trên Ubuntu bằng `bash test/package.sh`.
