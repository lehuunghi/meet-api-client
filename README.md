# Meet API Client cho aaPanel

Bộ cài website Trường học trên VPS riêng. Website chạy lõi Go, lưu dữ liệu học tập vào MySQL/MariaDB trên VPS và nhận cấu hình Live, SFU, máy ghi theo tên miền từ [Meet API](https://meet.a.org.vn/admin). VPS khách cần Ubuntu 24.04 x86_64, aaPanel đang chạy Nginx và MySQL/MariaDB, cùng quyền sudo. Bộ cài cung cấp một website Meet trên mỗi VPS, bên cạnh các website khác do aaPanel quản lý.

## Cài đặt

1. Tại **Meet API → Thêm website**, đăng ký tên miền của trường và cấu hình Live cần dùng.
2. Trỏ tên miền về VPS. Cổng 80 và 443 cần truy cập được từ Internet để cấp chứng chỉ và xác minh tên miền. Chọn tên miền chưa có cấu hình Nginx. Nếu Cloudflare đang bật proxy và chặn xác minh HTTP, chuyển bản ghi sang **DNS only** trong lúc cài.
3. Mở **aaPanel → Terminal**, đổi `truong1.tn.edu.vn` thành tên miền đã đăng ký, rồi chạy một dòng sau.

```bash
curl -fSL --proto '=https' --proto-redir '=https' https://github.com/lehuunghi/meet-api-client/releases/latest/download/install.sh -o meet-client-install.sh && sudo bash meet-client-install.sh --domain truong1.tn.edu.vn
```

Nếu Terminal đang chạy bằng tài khoản root, có thể bỏ `sudo`. Khi MySQL yêu cầu xác thực, nhập mật khẩu root MySQL từ aaPanel khi bộ cài hỏi. Mật khẩu root chỉ dùng để tạo database và không được lưu vào cấu hình website.

4. Trong **Meet API → Website → Chi tiết → Kết nối website**, dùng **Mã website** đã cấp hoặc bấm **Tạo mã website**. Mở `https://tên-miền/setup` và nhập mã, hoặc bấm **Mở trang khởi tạo** ngay bên cạnh mã. Sau đó tạo trường và mật khẩu quản trị. Mã có hiệu lực 24 giờ, dùng một lần và gắn với đúng website. ID website dùng để nhận diện khi kết nối.

Bộ cài tải gói đã ký, dùng lại Nginx và MySQL/MariaDB của aaPanel, tạo cơ sở dữ liệu riêng và khởi động website qua systemd. Redis của website chỉ nghe trên socket riêng. Nếu chưa có sẵn chương trình Redis, bộ cài dùng gói `redis-tools` của Ubuntu, không tạo thêm dịch vụ Redis dùng cổng công khai. Máy ghi là tùy chọn cấu hình trên Meet API.

Tên miền đã có website sẽ được báo trùng. Bộ cài không ghi đè vhost hiện hữu hoặc nhận quyền sử dụng database cùng tên đã tồn tại. Với domain đang phục vụ website khác, dùng tên miền mới hoặc dời cấu hình cũ có sao lưu rồi mới cài.

## Theo dõi, sao lưu và cập nhật

- Xem trạng thái với `systemctl status meet-site` và nhật ký với `journalctl -u meet-site -n 80`.
- Vhost của website nằm tại `/www/server/panel/vhost/nginx/meet-site-<tên-miền>.conf`. Nginx vẫn do aaPanel quản lý. Giao diện Website của aaPanel có thể không liệt kê vhost do bộ cài tạo.
- Trong Meet API, cấu hình **Cloudflare SFU**, **Máy ghi và R2 video** và **Sao lưu R2** ở chi tiết website. Vì dữ liệu MySQL nằm trên VPS, dịch vụ sao lưu của VPS đóng gói, mã hóa và gửi dữ liệu lên R2 theo lịch của Meet API. Lưu bản sao khóa `/etc/meet-site/backup-identity.age` riêng để giải mã.
- Trong Meet API, khai báo commit 40 ký tự và URL `install.sh` **của bản phát hành cụ thể**. Sau đó chọn **Cập nhật phiên bản mới nhất** ở website cần nâng cấp. Client xác minh chữ ký, sao lưu SQL và đợi kết thúc buổi Live.
- Khi chuyển VPS đã cài bằng v0.1.x hoặc v0.2.0 sang v0.2.1, tải `install.sh` của bản mới và chạy một lần `sudo bash install.sh --refresh-tools` trước khi yêu cầu cập nhật lõi. Bước này cập nhật công cụ đồng bộ, sao lưu và kiểm tra giao diện sau nâng cấp, dùng lại khóa phát hành và khóa giải mã dữ liệu đã có.
- Nếu cài bị ngắt trước khi hoàn tất, sửa lỗi được báo và chạy lại cùng lệnh cho cùng tên miền.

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
