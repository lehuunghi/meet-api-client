#!/usr/bin/env python3
"""Restore application data on a VPS enrolled to the same Meet website."""
import argparse
import fcntl
import os
from pathlib import Path, PurePosixPath
import shutil
import tarfile
import tempfile

from upgrade import APP, BASE, DATA, MARKER, check_idle, healthy, run
from sync import fetch_config, installed_version

CONFIG = DATA / "config"
CONFIG_PREFIX = PurePosixPath("var/lib/meet-site/config")
LOCAL_FILES = {"setup-token", "maintenance", "central-recording-policy", "central-recording-policy.json"}
MYSQL_DEFAULTS = f"--defaults-file={BASE / 'mysql-client.cnf'}"
MAX_DATA_SIZE = 128 * 1024**3


def stage(archive, work, site_id, owner):
    sql = work / "meet_site.sql"
    staged = work / "new-config"
    staged.mkdir(mode=0o750)
    os.chown(staged, owner.st_uid, owner.st_gid)
    seen = set()
    remaining = MAX_DATA_SIZE
    with tarfile.open(archive, "r|gz") as source:
        actual_id = None
        for member in source:
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts:
                raise ValueError("Bản sao chứa đường dẫn không hợp lệ.")
            if str(name) == "etc/meet-site/central-id":
                if actual_id is not None or not member.isfile() or not 1 <= member.size <= 80:
                    raise ValueError("ID website trong bản sao không hợp lệ.")
                actual_id = source.extractfile(member).read().decode("ascii").strip()
                continue
            if str(name) == "database/meet_site.sql":
                target = sql
            elif CONFIG_PREFIX in name.parents:
                relative = name.relative_to(CONFIG_PREFIX)
                if relative.parts[0] in LOCAL_FILES or member.isdir():
                    continue
                target = staged.joinpath(*relative.parts)
            else:
                continue
            remaining -= member.size
            if not member.isfile() or name in seen or remaining < 0:
                raise ValueError("Tệp dữ liệu trong bản sao không hợp lệ.")
            seen.add(name)
            target.parent.mkdir(mode=0o750, parents=True, exist_ok=True)
            with source.extractfile(member) as data, target.open("xb") as output:
                shutil.copyfileobj(data, output)
    if actual_id != site_id or not sql.is_file() or not sql.stat().st_size:
        raise ValueError("Bản sao thiếu database hoặc thuộc website khác.")
    for child in staged.rglob("*"):
        os.chown(child, owner.st_uid, owner.st_gid)
        child.chmod(0o750 if child.is_dir() else 0o600)
    return sql, staged


def replace_database(sql):
    mysql = (APP / "mysql", MYSQL_DEFAULTS, "--binary-mode", "--local-infile=0")
    run(*mysql, "--execute", "DROP DATABASE IF EXISTS meet_site", timeout=900)
    with sql.open("rb") as dump:
        run(*mysql, stdin=dump, timeout=3600)


def restore(sql, staged, owner, work, version):
    previous_sql = work / "previous.sql"
    previous_config = work / "previous-config"
    stopped = database_changed = config_changed = False
    MARKER.touch(mode=0o600, exist_ok=False)
    os.chown(MARKER, owner.st_uid, owner.st_gid)
    try:
        if not check_idle():
            raise ValueError("Hãy kết thúc buổi Live trước khi khôi phục.")
        run("systemctl", "stop", "meet-site.service")
        stopped = True
        with previous_sql.open("wb") as output:
            run(APP / "mysql-dump", MYSQL_DEFAULTS, "--no-tablespaces", "--single-transaction",
                "--quick", "--databases", "meet_site", stdout=output, timeout=900)
        database_changed = True
        replace_database(sql)
        CONFIG.rename(previous_config)
        config_changed = True
        staged.rename(CONFIG)
        run("systemctl", "restart", "meet-site-redis.service")
        run("systemctl", "start", "meet-site.service")
        if not healthy(version):
            raise RuntimeError("Website không vượt qua kiểm tra sau khi phục hồi.")
    except BaseException:
        try:
            if database_changed:
                run("systemctl", "stop", "meet-site.service")
                replace_database(previous_sql)
            if config_changed:
                if CONFIG.exists():
                    CONFIG.rename(work / "failed-config")
                previous_config.rename(CONFIG)
            if stopped:
                run("systemctl", "start", "meet-site.service")
        except BaseException as error:
            (work / "keep").touch()
            raise RuntimeError(f"Khôi phục an toàn chưa hoàn tất. Dữ liệu cứu hộ còn tại {work}.") from error
        raise
    finally:
        MARKER.unlink(missing_ok=True)
        (previous_config / "maintenance").unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--key", required=True, type=Path, help="Tệp khóa age riêng của bản sao")
    parser.add_argument("--confirm-domain", required=True, help="Tên miền đang cài trên VPS đích")
    args = parser.parse_args()
    os.umask(0o077)
    if os.geteuid() != 0 or args.confirm_domain != (BASE / "domain").read_text().strip():
        parser.error("Cần sudo và đúng tên miền cài đặt trên VPS đích.")
    with open("/run/lock/meet-site-install", "w") as install_lock, open("/run/lock/meet-site-backup", "w") as backup_lock:
        fcntl.flock(install_lock, fcntl.LOCK_EX)
        fcntl.flock(backup_lock, fcntl.LOCK_EX)
        identity = fetch_config()["id"]
        version = installed_version()
        if not version or not healthy(version) or not check_idle() or MARKER.exists():
            raise RuntimeError("Website đích cần hoạt động ổn định và không có buổi Live.")
        work = Path(tempfile.mkdtemp(prefix="restore-", dir=DATA))
        try:
            archive = work / "website.tar.gz"
            run("age", "--decrypt", "-i", args.key, "-o", archive, args.archive, timeout=3600)
            owner = CONFIG.stat()
            sql, staged = stage(archive, work, identity, owner)
            archive.unlink()
            restore(sql, staged, owner, work, version)
        finally:
            if not (work / "keep").exists():
                shutil.rmtree(work)
    print("Đã phục hồi database và cấu hình website.")


if __name__ == "__main__":
    main()
