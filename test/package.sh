#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "${BASH_SOURCE[0]}")/.."
for script in install/*.sh scripts/*.sh; do bash -n "$script"; done
python3 -m py_compile install/*.py scripts/prepare-runtime.py

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out "$work/key.pem" 2>/dev/null
openssl pkey -in "$work/key.pem" -pubout >"$work/key.pub"
bundle=meet-school-linux-amd64.tar.gz
mkdir -p "$work/site/web"
printf 'binary\n' >"$work/site/meet"
printf '<!doctype html>\n' >"$work/site/web/index.html"
tar -czf "$work/$bundle" -C "$work/site" meet web
updates='https://github.com/lehuunghi/meet-api-client/releases/download'
bash scripts/package-release.sh "$work" https://meet.a.org.vn "$updates/v0.1.0" "$work/key.pem" "$updates"
bash -n "$work/install.sh"
test "$(grep -c 'User-Agent.*Meet-API-Client/1.0' "$work/install.sh")" = 3
bash "$work/install.sh" --help | grep -- --domain
bash "$work/install.sh" --help | grep -- --attach-aapanel
grep -Fx "update_origin='$updates'" "$work/install.sh"
grep -Fx "releases='$updates/v0.1.0'" "$work/install.sh"
if grep -Eq '^@(SYNC_PY|BACKUP_PY|BACKUP_UNITS|UPGRADE_PY|RESTORE_PY|ATTACH_AAPANEL_SH)@$' "$work/install.sh"; then
  exit 1
fi
(
  tmp="$work"
  domain=school.example.org
  printf 'expected proof\n' >"$tmp/proof"
  printf '0\n' >"$tmp/requests"
  eval "$(sed -n '/^verify_enrollment_route()/,/^}$/p' "$work/install.sh")"
  curl() {
    local count
    count=$(<"$tmp/requests")
    printf '%d\n' "$((count + 1))" >"$tmp/requests"
    case $count in
      0) printf '404' ;;
      1) printf 'old website\n' >"$tmp/proof-served"; printf '200' ;;
      *) cp "$tmp/proof" "$tmp/proof-served"; printf '200' ;;
    esac
  }
  sleep() { :; }
  die() { printf '%s\n' "$*" >&2; exit 1; }
  verify_enrollment_route
  test "$(<"$tmp/requests")" = 3
)
openssl dgst -sha256 -verify "$work/key.pub" -signature "$work/$bundle.sig" "$work/$bundle"
printf 'tampered\n' >>"$work/$bundle"
if openssl dgst -sha256 -verify "$work/key.pub" -signature "$work/$bundle.sig" "$work/$bundle" 2>/dev/null; then
  exit 1
fi
