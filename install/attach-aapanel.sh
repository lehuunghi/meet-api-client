# The installer sources these functions when attaching to a panel-managed static site.
prepare_aapanel() {
  vhost="$vhost_dir/$domain.conf"
  rewrite="$(dirname -- "$vhost_dir")/rewrite/$domain.conf"
  [[ -f $vhost && ! -L $vhost ]] ||
    die 'Thêm website Static trong aaPanel, đặt tên website trùng tên miền và bật SSL trước.'
  grep -Fxq "# configuration file $vhost:" "$tmp/nginx.txt" ||
    die 'Cấu hình website này chưa được Nginx của aaPanel nạp.'
  if ! awk -v path="$rewrite" '$1 == "include" && ($2 == path ";" || ($2 == path && $3 == ";")) { found=1 } END { exit !found }' "$vhost"; then
    rewrite="$(dirname -- "$rewrite")/nginx/$domain.conf"
  fi
  [[ -f $rewrite && ! -L $rewrite && $(realpath -- "$rewrite") == "$rewrite" ]] ||
    die 'Không tìm thấy tệp URL Rewrite của website Static trong aaPanel.'
  python3 - "$vhost" "$rewrite" "$domain" <<'PY' || return 1
import pathlib
import re
import sys

vhost, rules = map(pathlib.Path, sys.argv[1:3])
domain = sys.argv[3]
site = vhost.read_text(encoding="utf-8")
if "#REWRITE-START" not in site or not re.search(
    rf"^\s*include[ \t]+{re.escape(str(rules))}[ \t]*;", site, re.M
):
    sys.exit("Website chưa có khối URL Rewrite do aaPanel quản lý.")
names = re.findall(r"^[ \t]*server_name\s+([^;]+);", site, re.M)
if not names or any(domain not in line.lower().split() for line in names):
    sys.exit("Tên miền chưa được gán cho đúng website trong aaPanel.")
if re.search(r"^[ \t]*include\s+[^;]*enable-php-(?!00\.conf)[^;]+;", site, re.M):
    sys.exit("Chọn phiên bản PHP là Static cho website trong aaPanel.")
roots = set(re.findall(r"^[ \t]*root[ \t]+([^;]+);", site, re.M))
if len(roots) != 1:
    sys.exit("Website Static cần một thư mục gốc riêng.")
root = pathlib.Path(roots.pop().strip().strip("\"'"))
if not root.is_absolute() or root != root.resolve() or not root.is_dir() or root == pathlib.Path("/"):
    sys.exit("Thư mục gốc của website không hợp lệ.")
panel = vhost.parents[2]
templates = {"index.html": "defaultDoc.html", "404.html": "404.html", "502.html": "502.html"}
for item in root.iterdir():
    if item.name == ".well-known" and item.is_dir() and not item.is_symlink():
        continue
    if not item.is_symlink() and item.is_file():
        if item.name in {".user.ini", ".htaccess"}:
            continue
        template = panel / "data" / templates.get(item.name, "")
        if item.name in templates and template.is_file() and item.read_bytes().strip() == template.read_bytes().strip():
            continue
    sys.exit("Thư mục website đã có nội dung riêng. Chọn một website Static mới, chưa có dữ liệu.")
config = rules.read_text(encoding="utf-8")
if any(line.strip() and not line.lstrip().startswith("#") for line in config.splitlines()):
    sys.exit("URL Rewrite của website đã có quy tắc. Chọn một website Static mới.")
PY
  cp -p -- "$rewrite" "$tmp/original-rewrite"
  cp -- "$vhost" "$tmp/original-vhost"
  curl --noproxy '*' --proto '=https' --silent --show-error --fail --max-time 12 \
    --resolve "$domain:443:127.0.0.1" "https://$domain/" --output /dev/null ||
    die 'Cần bật SSL hợp lệ trong aaPanel và kiểm tra website Static qua HTTPS trước.'
}

replace_aapanel_rules() {
  local replacement
  replacement=$(mktemp "$rewrite.meet.XXXXXX")
  if ! cat "$1" >"$replacement" || ! chmod --reference="$2" "$replacement" ||
     ! chown --reference="$2" "$replacement" || ! mv -fT -- "$replacement" "$rewrite"; then
    rm -f -- "$replacement"
    return 1
  fi
}

attach_aapanel() {
  [[ ! -L $rewrite && ! -L $vhost ]] && cmp -s -- "$rewrite" "$tmp/original-rewrite" &&
    cmp -s -- "$vhost" "$tmp/original-vhost" ||
      die 'Cấu hình aaPanel vừa thay đổi. Kiểm tra lại rồi chạy lại bộ cài.'
  cat "$tmp/original-rewrite" >"$tmp/meet-rewrite"
  printf '\n# Meet API Client: %s\n' "$domain" >>"$tmp/meet-rewrite"
  write_routes >>"$tmp/meet-rewrite"
  cat >>"$tmp/meet-rewrite" <<'NGINX'
  location ^~ /assets/ {
    root /opt/meet-site/web;
    try_files $uri =404;
  }
  # Keep aaPanel's own error pages, certificate challenges and hidden-file rules.
  location ~ "^/(?!(?:404|502)[.]html$)[^.]" {
    root /opt/meet-site/web;
    try_files $uri /index.html;
  }
NGINX
  replace_aapanel_rules "$tmp/meet-rewrite" "$tmp/original-rewrite"
  attached=true
  if ! "$nginx" -T >"$tmp/nginx.txt" 2>&1 ||
     ! grep -Fxq "# configuration file $rewrite:" "$tmp/nginx.txt" ||
     ! "$nginx" -s reload; then
    awk '/(emerg|warn|error)/' "$tmp/nginx.txt" >&2
    die 'Không nạp được quy tắc Meet vào website aaPanel.'
  fi
}

rollback_aapanel() {
  if [[ ! -L $rewrite ]] && cmp -s -- "$rewrite" "$tmp/meet-rewrite"; then
    if replace_aapanel_rules "$tmp/original-rewrite" "$tmp/original-rewrite" &&
       "$nginx" -t && "$nginx" -s reload; then
      printf '%s\n' 'Đã khôi phục URL Rewrite ban đầu của website aaPanel.' >&2
      return
    fi
  fi
  printf 'Kiểm tra URL Rewrite của %s. Bản gốc còn tại %s/original-rewrite\n' "$domain" "$tmp" >&2
  keep_tmp=true
}
