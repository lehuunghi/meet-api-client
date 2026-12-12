#!/usr/bin/env bash
set -euo pipefail
umask 077
api='@MEET_API_ORIGIN@'
releases='@RELEASE_ORIGIN@'
update_origin='@UPDATE_ORIGIN@'
public_key='@RELEASE_KEY@'
account=meet-site
base=/etc/meet-site
app=/opt/meet-site
data=/var/lib/meet-site
docroot=/var/lib/meet-site-acme
nginx=/www/server/nginx/sbin/nginx
vhost_dir=/www/server/panel/vhost/nginx
db_bin=/www/server/mysql/bin
origin_pattern='^https://[a-zA-Z0-9.-]+$'
domain_pattern='^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,62}$'
die() { printf '%s\n' "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
  printf '%s\n' 'Gắn vào website Static có sẵn: sudo bash install.sh --domain ten-mien --attach-aapanel' \
    'Cài với tên miền chưa có website: sudo bash install.sh --domain ten-mien' \
    'Làm mới công cụ cho VPS đã cài: sudo bash install.sh --refresh-tools'
  exit 0
fi
[[ $EUID = 0 ]] || die 'Chạy bộ cài với sudo.'
[[ $api =~ $origin_pattern && $releases == https://* && $update_origin == https://* && $public_key != @* ]] || die 'Dùng install.sh từ bản phát hành.'
. /etc/os-release
[[ $ID = ubuntu && $VERSION_ID = 24.04 && $(uname -m) = x86_64 ]] || die 'Cần Ubuntu 24.04 x86_64.'
[[ -x $nginx && -d $vhost_dir && -s /www/server/nginx/logs/nginx.pid ]] || die 'Cần Nginx đang chạy do aaPanel quản lý.'
mysql=$db_bin/mysql
dump=$db_bin/mysqldump
[[ ! -x $db_bin/mariadb ]] || mysql=$db_bin/mariadb
[[ ! -x $db_bin/mariadb-dump ]] || dump=$db_bin/mariadb-dump
[[ -x $mysql && -x $dump ]] || die 'Cần MySQL hoặc MariaDB do aaPanel quản lý.'
exec 9>/run/lock/meet-site-install
flock -n 9 || die 'Một lượt cài khác đang chạy.'

mode=standalone
refresh=false
case $# in
  0) read -r -p 'Tên miền website đã trỏ về VPS: ' domain </dev/tty ;;
  1) [[ $1 == --refresh-tools && -f $base/installed && -s $base/domain && -s $base/central-origin ]] ||
       die 'Xem cách dùng bằng --help.'
     [[ $(<"$base/central-origin") == "$api" ]] || die 'VPS sử dụng Meet API khác.'
     refresh=true
     domain=$(<"$base/domain") ;;
  2|3) [[ $1 == --domain && (${3:-} == --attach-aapanel || $# == 2) ]] || die 'Xem cách dùng bằng --help.'
       domain=$2
       if [[ $# == 3 ]]; then mode=aapanel; fi ;;
  *) die 'Xem cách dùng bằng --help.' ;;
esac
domain=${domain,,}
[[ ${#domain} -le 253 && $domain =~ $domain_pattern ]] || die 'Tên miền không hợp lệ.'
vhost="$vhost_dir/meet-site-$domain.conf"
vhost_marker="# Meet API Client: $domain"
[[ ! -L $vhost ]] || die 'Cấu hình Nginx đích là liên kết tượng trưng.'
[[ ! -e $base/domain || $(<"$base/domain") == "$domain" ]] || die 'VPS đã có website Meet với tên miền khác.'
[[ $refresh == true || ! -e $base/installed ]] ||
  die 'Website đã được cài. Dùng chức năng cập nhật trong Meet API.'
getent ahosts "$domain" >/dev/null || die 'Tên miền chưa phân giải được DNS.'

tmp=$(mktemp -d)
attached=false
keep_tmp=false
proof_file=
cleanup() {
  local result=$?
  if [[ -n $proof_file ]]; then rm -f -- "$proof_file"; fi
  if [[ $attached == true && $result != 0 ]]; then rollback_aapanel; fi
  if [[ $keep_tmp == false ]]; then rm -rf -- "$tmp"; fi
  return "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"$nginx" -T >"$tmp/nginx.txt" 2>&1 || die 'Cấu hình Nginx hiện tại không hợp lệ.'
[[ ! -e $vhost || $(head -n1 "$vhost") == "$vhost_marker" ]] || die 'Tệp Nginx đích đã có cấu hình khác.'
@ATTACH_AAPANEL_SH@
if [[ $refresh == false && $mode == aapanel ]]; then
  [[ ! -e $vhost ]] || die 'Tên miền đang dùng cấu hình Meet kiểu cũ.'
  prepare_aapanel
elif [[ $refresh == false && ! -e $vhost ]] && awk -v domain="$domain" '
  { sub(/#.*/, "") }
  /(^|[[:space:]])server_name[[:space:]]/ { names=1 }
  names {
    gsub(/;/, " ; ")
    for (i=1; i<=NF && $i!=";"; i++) if (tolower($i)==domain) found=1
    if (index($0, ";")) names=0
  }
  END { exit !found }
' "$tmp/nginx.txt"; then
  die 'Tên miền đã có cấu hình Nginx. Với website Static mới trong aaPanel, dùng thêm --attach-aapanel.'
fi
install_backup() {
  cat >"$tmp/backup.py" <<'PY'
@BACKUP_PY@
PY
  cat >"$tmp/restore.py" <<'PY'
@RESTORE_PY@
PY
  for script in backup.py restore.py; do
    install -m 0750 "$tmp/$script" "$app/.$script.new"
    mv -fT "$app/.$script.new" "$app/$script"
  done
  bash <<'BACKUP_UNITS'
@BACKUP_UNITS@
BACKUP_UNITS
  printf 'Lưu khóa khôi phục VPS riêng: %s\n' "$base/backup-identity.age"
}

install_updates() {
  if [[ -s $base/release.pub ]] && ! cmp -s "$base/release.pub" <(printf '%s' "$public_key" | openssl base64 -d -A); then
    die 'Khóa phát hành khác khóa đã lưu trên VPS.'
  fi
  printf '%s' "$public_key" | openssl base64 -d -A >"$base/release.pub"
  printf '%s\n' "$update_origin" >"$base/release-origin"
  cat >"$tmp/sync.py" <<'PY'
@SYNC_PY@
PY
  cat >"$tmp/upgrade.py" <<'PY'
@UPGRADE_PY@
PY
  for script in sync.py upgrade.py; do
    install -m 0750 "$tmp/$script" "$app/.$script.new"
    mv -fT "$app/.$script.new" "$app/$script"
  done
  cat >/etc/systemd/system/meet-site-upgrade.service <<'UNIT'
[Unit]
Description=Install a signed update for Meet website
After=network-online.target mysqld.service mariadb.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/meet-site/upgrade.py
TimeoutStartSec=25min
NoNewPrivileges=true
ProtectHome=true
PrivateTmp=true
UNIT
  chmod 0644 /etc/systemd/system/meet-site-upgrade.service
  systemctl daemon-reload
}

if [[ $refresh == true ]]; then
  install_updates
  install_backup
  systemctl start meet-site-sync.service
  printf '%s\n' 'Đã làm mới đồng bộ và sao lưu. Chọn cập nhật phiên bản trong Meet API.'
  exit 0
fi

redis=/usr/bin/redis-server
packages=()
for pair in curl:curl openssl:openssl python3:python3 age:age; do
  command -v "${pair%%:*}" >/dev/null || packages+=("${pair#*:}")
done
if [[ $mode == standalone ]] && ! command -v certbot >/dev/null; then packages+=(certbot); fi
[[ -s /etc/ssl/certs/ca-certificates.crt ]] || packages+=(ca-certificates)
[[ -x $redis || -x /usr/bin/redis-check-rdb ]] || packages+=(redis-tools)
export DEBIAN_FRONTEND=noninteractive
if (( ${#packages[@]} )); then
  apt-get update
  apt-get install -y --no-install-recommends "${packages[@]}"
fi
if [[ ! -s $base/domain ]] || ! systemctl is-active --quiet meet-site.service; then
  python3 - <<'PY' || die 'Cổng nội bộ 18080 đang được dịch vụ khác sử dụng.'
import socket

with socket.socket() as listener:
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 18080))
PY
fi
if [[ ! -x $redis ]]; then
  # On Ubuntu 24.04 redis-server invokes this same executable via a symlink.
  [[ -x /usr/bin/redis-check-rdb ]] || die 'Cần cài Redis trong aaPanel.'
  install -d -m 0755 "$app/bin"
  ln -sfn /usr/bin/redis-check-rdb "$app/bin/redis-server"
  redis="$app/bin/redis-server"
fi
"$redis" --version >/dev/null || die 'Không chạy được Redis trên VPS này.'
curl --proto '=https' --proto-redir '=https' --max-time 600 -fsSL "$releases/meet-school-linux-amd64.tar.gz" -o "$tmp/bundle.tar.gz"
curl --proto '=https' --proto-redir '=https' --max-time 30 -fsSL "$releases/meet-school-linux-amd64.tar.gz.sig" -o "$tmp/bundle.sig"
printf '%s' "$public_key" | openssl base64 -d -A >"$tmp/release.pub"
openssl dgst -sha256 -verify "$tmp/release.pub" -signature "$tmp/bundle.sig" "$tmp/bundle.tar.gz"
python3 - "$tmp" <<'PY'
import pathlib, sys, tarfile

work = pathlib.Path(sys.argv[1])
(work / "bundle").mkdir()
with tarfile.open(work / "bundle.tar.gz", "r:gz") as bundle:
    bundle.extractall(work / "bundle", filter="data")
PY
[[ -f $tmp/bundle/meet && -f $tmp/bundle/web/index.html && -s $tmp/bundle/release-version ]] ||
  die 'Gói cài thiếu dịch vụ, giao diện hoặc mã bản phát hành.'
version=$(<"$tmp/bundle/release-version")
[[ $version =~ ^[a-f0-9]{40}$ ]] || die 'Mã bản phát hành không hợp lệ.'

if ! id "$account" >/dev/null 2>&1; then
  useradd --system --user-group --home-dir "$data" --shell /usr/sbin/nologin "$account"
fi
[[ $(id -u "$account") != 0 && $(getent passwd "$account" | cut -d: -f6) = "$data" ]] || die 'Tên tài khoản hệ thống đang được sử dụng.'
install -d -o root -g "$account" -m 0750 "$base"
install -d -o "$account" -g "$account" -m 0750 "$data/config"
install -d -m 0755 "$app" "$app/web" "$docroot/.well-known/acme-challenge"
install -m 0755 "$tmp/bundle/meet" "$app/meet"
cp -R "$tmp/bundle/web/." "$app/web/"
chmod -R a+rX "$app/web"
install -m 0600 "$tmp/bundle/release-version" "$base/release-version"
printf '%s\n' "$domain" >"$base/domain"
printf '%s\n' "$api" >"$base/central-origin"
printf '%s\n' "$vhost" >"$base/nginx-vhost"
if [[ ! -s $base/central-token ]]; then
  openssl rand -hex 32 >"$base/central-token"
fi
chgrp "$account" "$base/central-token"
chmod 0640 "$base/central-token"

ln -sfn "$mysql" "$app/mysql"
ln -sfn "$dump" "$app/mysql-dump"
root_mysql=("$mysql" --protocol=SOCKET --user=root --batch --skip-column-names)
if [[ ! -s $base/mysql-client.cnf || ! -s $base/mysql-port ]] ||
   ! "$mysql" --defaults-file="$base/mysql-client.cnf" --database=meet_site --execute='SELECT 1' >/dev/null 2>&1; then
  if ! db_port=$("${root_mysql[@]}" --execute='SELECT @@port' 2>/dev/null); then
    printf '%s\n' 'Nhập mật khẩu root MySQL/MariaDB trong aaPanel → Databases khi được hỏi.' >&2
    python3 - "$tmp/mysql-root.cnf" <<'PY'
from getpass import getpass
import json, pathlib, sys

password = getpass("Mật khẩu root MySQL: ")
pathlib.Path(sys.argv[1]).write_text("[client]\npassword=" + json.dumps(password, ensure_ascii=False) + "\n")
PY
    root_mysql=("$mysql" --defaults-file="$tmp/mysql-root.cnf" --protocol=SOCKET --user=root --batch --skip-column-names)
    db_port=$("${root_mysql[@]}" --execute='SELECT @@port') || die 'Không kết nối được MySQL của aaPanel.'
  fi
  [[ $db_port =~ ^[0-9]{1,5}$ && $db_port -gt 0 && $db_port -le 65535 ]] || die 'Cổng MySQL không hợp lệ.'
  if [[ ! -s $base/mysql-password ]]; then
    collisions=$("${root_mysql[@]}" --execute="
      SELECT (SELECT COUNT(*) FROM information_schema.schemata WHERE schema_name='meet_site')
           + (SELECT COUNT(*) FROM mysql.user WHERE user='meet_site');")
    [[ $collisions == 0 ]] || die 'Tên cơ sở dữ liệu hoặc tài khoản MySQL meet_site đã được sử dụng.'
    openssl rand -hex 24 >"$base/mysql-password"
  fi
  sql_password=$(<"$base/mysql-password")
  [[ $sql_password =~ ^[a-f0-9]{48}$ ]] || die 'Mật khẩu SQL cục bộ không hợp lệ.'
  "${root_mysql[@]}" <<SQL
CREATE DATABASE IF NOT EXISTS meet_site CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS 'meet_site'@'127.0.0.1' IDENTIFIED BY '$sql_password';
GRANT ALL PRIVILEGES ON meet_site.* TO 'meet_site'@'127.0.0.1';
SQL
  rm -f "$tmp/mysql-root.cnf"
  cat >"$base/mysql-client.cnf" <<CNF
[client]
protocol=TCP
host=127.0.0.1
port=$db_port
user=meet_site
password=$sql_password
CNF
  if ! "$dump" --version | grep -qi mariadb; then
    printf '\n[mysqldump]\nset-gtid-purged=OFF\n' >>"$base/mysql-client.cnf"
  fi
  printf '%s\n' "$db_port" >"$base/mysql-port"
fi
sql_password=$(<"$base/mysql-password")
[[ $sql_password =~ ^[a-f0-9]{48}$ ]] || die 'Mật khẩu SQL cục bộ không hợp lệ.'
db_port=$(<"$base/mysql-port")
"$mysql" --defaults-file="$base/mysql-client.cnf" --database=meet_site --execute='SELECT 1' >/dev/null ||
  die 'Ứng dụng chưa kết nối được MySQL qua 127.0.0.1.'
printf 'meet_site:%s@tcp(127.0.0.1:%s)/meet_site?parseTime=true&charset=utf8mb4\n' "$sql_password" "$db_port" >"$base/mysql-dsn"
chgrp "$account" "$base/mysql-dsn"
chmod 0640 "$base/mysql-dsn"
unset sql_password

cat >/etc/systemd/system/meet-site-redis.service <<UNIT
[Unit]
Description=Redis for Meet website
[Service]
User=$account
Group=$account
RuntimeDirectory=meet-site-redis
RuntimeDirectoryMode=0700
ExecStart=$redis --port 0 --unixsocket /run/meet-site-redis/redis.sock --unixsocketperm 700 --save ""
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
UNIT
cat >"$base/website.env" <<ENV
APP_ORIGIN=https://$domain
HTTP_LISTEN=127.0.0.1:18080
CONFIG_DIR=$data/config
MYSQL_DSN_FILE=$base/mysql-dsn
REDIS_URL=unix:///run/meet-site-redis/redis.sock
MEET_CENTRAL_URL=$api
MEET_CENTRAL_TOKEN_FILE=$base/central-token
MEET_CENTRAL_CONFIG=$base/central.json
ENV
cat >/etc/systemd/system/meet-site.service <<UNIT
[Unit]
Description=Meet School website
After=network-online.target mysqld.service mariadb.service meet-site-redis.service
Requires=meet-site-redis.service
[Service]
User=$account
Group=$account
EnvironmentFile=$base/website.env
ExecStartPre=$app/meet migrate
ExecStart=$app/meet
Restart=on-failure
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$data/config
[Install]
WantedBy=multi-user.target
UNIT

write_routes() {
  cat <<NGINX
  add_header X-Content-Type-Options nosniff always;
  add_header X-Frame-Options SAMEORIGIN always;
  add_header Referrer-Policy strict-origin-when-cross-origin always;
  location = /.well-known/meet-api-enrollment {
    root $docroot;
    default_type text/plain;
    add_header Cache-Control "no-store";
    try_files \$uri =404;
  }
  location ^~ /api/ {
    client_max_body_size 32m;
    proxy_pass http://127.0.0.1:18080;
    proxy_http_version 1.1;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-Proto \$scheme;
    proxy_set_header X-Real-IP \$remote_addr;
    proxy_set_header Upgrade \$http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_buffering off;
    proxy_read_timeout 3600;
  }
  location = / {
    proxy_pass http://127.0.0.1:18080/website;
    proxy_set_header Host \$host;
    proxy_intercept_errors on;
    error_page 418 =200 /index.html;
  }
  location ~ ^/(khoa-hoc/|bai-giang/|chinh-sach/|bai-viet/|sitemap\.xml$|robots\.txt$) {
    proxy_pass http://127.0.0.1:18080;
    proxy_set_header Host \$host;
    proxy_set_header X-Forwarded-Proto \$scheme;
  }
NGINX
}

write_vhost() {
  local http_ipv6= tls_ipv6=
  if [[ -s /proc/net/if_inet6 ]]; then
    http_ipv6='  listen [::]:80;'
    tls_ipv6='  listen [::]:443 ssl;'
  fi
  rm -f "$tmp/last-vhost"
  test ! -e "$vhost" || cp "$vhost" "$tmp/last-vhost"
  cat >"$tmp/vhost" <<NGINX
$vhost_marker
server {
  listen 80;
  $http_ipv6
  server_name $domain;
  location ^~ /.well-known/acme-challenge/ { root $docroot; }
  location / { return 301 https://\$host\$request_uri; }
}
NGINX
  if [[ $1 = tls ]]; then
    {
      cat <<NGINX
server {
  listen 443 ssl;
  $tls_ipv6
  server_name $domain;
  ssl_certificate /etc/letsencrypt/live/$domain/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/$domain/privkey.pem;
  root $app/web;
NGINX
      write_routes
      cat <<'NGINX'
  location / { try_files $uri $uri/ /index.html; }
}
NGINX
    } >>"$tmp/vhost"
  fi
  install -m 0644 "$tmp/vhost" "$vhost.new"
  mv -fT "$vhost.new" "$vhost"
  if ! "$nginx" -T >"$tmp/nginx.txt" 2>&1 ||
     ! grep -Fxq "# configuration file $vhost:" "$tmp/nginx.txt" ||
     ! "$nginx" -s reload; then
    awk '/(emerg|warn|error)/' "$tmp/nginx.txt" >&2
    if [[ -f $tmp/last-vhost ]]; then cp "$tmp/last-vhost" "$vhost"; else rm -f "$vhost"; fi
    die 'Không nạp được cấu hình website vào Nginx của aaPanel.'
  fi
}

# The proof is public, while its preimage remains on this VPS. Publish the file
# before reloading Nginx so the new workers can serve it immediately.
sha256sum < <(tr -d '\n' <"$base/central-token") | cut -d' ' -f1 >"$tmp/proof"
proof_file="$docroot/.well-known/meet-api-enrollment"
install -m 0644 "$tmp/proof" "$proof_file"

if [[ $mode == aapanel ]]; then
  attach_aapanel
else
  if [[ ! -s /etc/letsencrypt/live/$domain/fullchain.pem || ! -s /etc/letsencrypt/live/$domain/privkey.pem ]] ||
     ! openssl x509 -checkend 86400 -noout -in "/etc/letsencrypt/live/$domain/fullchain.pem" >/dev/null; then
    write_vhost http
    certbot certonly --webroot -w "$docroot" -d "$domain" --cert-name "$domain" \
      --agree-tos --register-unsafely-without-email --non-interactive --keep-until-expiring
  fi
  write_vhost tls
  install -d -m 0755 /etc/letsencrypt/renewal-hooks/deploy
  cat >/etc/letsencrypt/renewal-hooks/deploy/meet-site-reload <<'HOOK'
#!/bin/sh
/www/server/nginx/sbin/nginx -t && /www/server/nginx/sbin/nginx -s reload
HOOK
  chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/meet-site-reload
fi

verify_enrollment_route() {
  local status=000 deadline=$((SECONDS + 20))
  while (( SECONDS < deadline )); do
    if status=$(curl --noproxy '*' --proto '=https' --silent --max-time 3 \
        --resolve "$domain:443:127.0.0.1" --output "$tmp/proof-served" --write-out '%{http_code}' \
        "https://$domain/.well-known/meet-api-enrollment") &&
       [[ $status == 200 ]] && cmp -s "$tmp/proof" "$tmp/proof-served"; then
      return
    fi
    sleep 1
  done
  if [[ $status == 200 ]]; then
    die "Bước xác minh $domain: Nginx trả HTTP 200 nhưng nội dung mã xác minh chưa đúng."
  fi
  die "Bước xác minh $domain: đường dẫn /.well-known/meet-api-enrollment chưa sẵn sàng qua HTTPS (HTTP ${status:-000}). Kiểm tra SSL và nhật ký Nginx của website."
}
printf '%s\n' 'Đang đợi Nginx phục vụ mã xác minh tên miền…'
verify_enrollment_route
python3 - "$api" "$domain" "$base" <<'PY'
import json, pathlib, re, sys, urllib.request
from urllib.error import HTTPError

api, domain, base = sys.argv[1:]
base = pathlib.Path(base)
credential = (base / "central-token").read_text().strip()
request = urllib.request.Request(
    api + "/v1/enroll",
    data=json.dumps({"domain": domain, "credential": credential}).encode(),
    headers={"Content-Type": "application/json", "User-Agent": "Meet-API-Client/1.0"},
)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

try:
    with urllib.request.build_opener(NoRedirect).open(request, timeout=25) as response:
        site = json.loads(response.read(8192))
except HTTPError as error:
    body = error.read(1024).strip()
    if error.code == 403 and body == b"error code: 1010":
        raise SystemExit("Cloudflare Browser Integrity Check từ chối bộ cài (HTTP 403, lỗi 1010).") from None
    if error.code == 403 and body.startswith(b"{"):
        try:
            if json.loads(body).get("error") == "Tên miền đã hết hạn sử dụng Meet.":
                raise SystemExit("Tên miền đã hết hạn sử dụng Meet. Kiểm tra Ngày hết hạn trong Meet API.") from None
        except (ValueError, AttributeError):
            pass
    raise SystemExit(f"Đăng ký Meet API thất bại (HTTP {error.code}). Kiểm tra domain đã được cấp và DNS đúng.")
if site.get("domain") != domain or not re.fullmatch("[a-f0-9]{32}", site.get("id", "")):
    raise SystemExit("Meet API trả về website không hợp lệ.")
(base / "central-id").write_text(site["id"] + "\n")
PY
rm -f -- "$proof_file"
proof_file=

install_updates
python3 "$app/sync.py"
cat >/etc/systemd/system/meet-site-sync.service <<UNIT
[Unit]
Description=Sync Meet website configuration
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 $app/sync.py
NoNewPrivileges=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=$base
UNIT
cat >/etc/systemd/system/meet-site-sync.timer <<'UNIT'
[Unit]
Description=Refresh Meet settings
[Timer]
OnBootSec=30s
OnUnitActiveSec=60s
[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable --now meet-site-redis meet-site meet-site-sync.timer
site_curl=(curl --noproxy '*' --max-time 5 --fail --silent --show-error --resolve "$domain:443:127.0.0.1")
for _ in {1..35}; do
  if "${site_curl[@]}" "https://$domain/api/health" >"$tmp/health.json" 2>/dev/null &&
     python3 - "$tmp/health.json" "$version" <<'PY'
import json, pathlib, sys

health = json.loads(pathlib.Path(sys.argv[1]).read_text())
sys.exit(not (health.get("status") == "ok" and health.get("commit") == sys.argv[2]))
PY
  then
    if [[ $mode == aapanel ]]; then
      "${site_curl[@]}" "https://$domain/setup" -o "$tmp/setup.html"
      cmp -s "$tmp/setup.html" "$app/web/index.html" || die 'Quy tắc aaPanel chưa phục vụ đúng trang khởi tạo Meet.'
      asset=$(sed -nE 's/.*src="(\/assets\/[^"]+\.js)".*/\1/p' "$tmp/setup.html" | head -n1)
      [[ -n $asset ]] || die 'Không tìm thấy nội dung giao diện Meet trong trang khởi tạo.'
      "${site_curl[@]}" "https://$domain$asset" -o "$tmp/web-asset"
      cmp -s "$tmp/web-asset" "$app/web$asset" || die 'Quy tắc aaPanel chưa phục vụ đúng tệp giao diện Meet.'
    fi
    install_backup
    touch "$base/installed"
    printf '\nWebsite: https://%s\nKhởi tạo quản trị: https://%s/setup\n' "$domain" "$domain"
    printf '%s\n' 'Dùng Mã website trong Meet API → Website → Chi tiết → Tạo mã website.'
    exit 0
  fi
  sleep 2
done
die 'Website chưa sẵn sàng. Kiểm tra journalctl -u meet-site và chạy lại bộ cài.'
