#!/usr/bin/env python3
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.request
from urllib.error import HTTPError

BASE = Path("/etc/meet-site")
APP = Path("/opt/meet-site")
target = BASE / "central.json"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = urllib.request.build_opener(NoRedirect)


def central_request(path, body=None, headers=None, with_tag=False):
    origin = (BASE / "central-origin").read_text().strip()
    token = (BASE / "central-token").read_text().strip()
    site = (BASE / "central-id").read_text().strip()
    req = urllib.request.Request(
        origin + path, data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": "Bearer " + token, "X-Meet-Site": site, "Content-Type": "application/json",
                 "User-Agent": "Meet-API-Client/1.0", **(headers or {})},
    )
    with opener.open(req, timeout=15) as response:
        value = json.loads(response.read(65537))
        return (value, response.headers.get("ETag")) if with_tag else value


def validate_config(config):
    if config.get("id") != (BASE / "central-id").read_text().strip() or config.get("domain") != (BASE / "domain").read_text().strip():
        raise ValueError("Central config does not belong to this website")
    return config


def fetch_config():
    return validate_config(central_request("/v1/config"))


def store_config(settings):
    fd, name = tempfile.mkstemp(dir=BASE, prefix="central.")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(settings, file)
        os.chown(name, 0, BASE.stat().st_gid)
        os.chmod(name, 0o640)
        os.replace(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def installed_version():
    local = BASE / "release-version"
    if local.is_file():
        value = local.read_text().strip()
    else:
        try:
            with opener.open("http://127.0.0.1:18080/api/health", timeout=3) as response:
                value = json.loads(response.read(2048)).get("commit", "")
        except OSError:
            return ""
    return value if re.fullmatch("[a-f0-9]{40}", value) else ""


def report_sfu_metrics():
    stamp = BASE / "sfu-metrics-reported"
    if stamp.is_file() and time.time() - stamp.stat().st_mtime < 300:
        return
    try:
        env = {**os.environ, "MYSQL_DSN_FILE": str(BASE / "mysql-dsn"),
               "REDIS_URL": "unix:///run/meet-site-redis/redis.sock"}
        process = subprocess.run([str(APP / "meet"), "managed-sfu-budget"], env=env,
                                 stdin=subprocess.DEVNULL, capture_output=True, timeout=8, check=True)
        central_request("/v1/sfu-metrics", json.loads(process.stdout))
        stamp.touch(mode=0o600)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Metrics are independent of the cached settings and upgrade flow.
        return


def sync():
    previous = json.loads(target.read_text()) if target.is_file() else None
    headers = {"X-Meet-Config": "local-v1"}
    if previous and previous.get("_etag") and not previous.get("revoked"):
        headers["If-None-Match"] = previous["_etag"]
    try:
        settings, tag = central_request("/v1/config", headers=headers, with_tag=True)
        validate_config(settings)
        if tag:
            settings["_etag"] = tag
    except HTTPError as error:
        if error.code == 304 and previous and "If-None-Match" in headers:
            settings = previous
        elif error.code == 401 and previous:
            try:
                reason = json.loads(error.read(1024)).get("error")
            except (ValueError, AttributeError):
                raise error from None
            if reason != "Website authentication failed":
                raise
            if not previous.get("revoked"):
                store_config({**previous, "revoked": True})
            return
        else:
            raise
    if settings != previous:
        store_config(settings)
    if not (BASE / "installed").is_file():
        return
    version = installed_version()
    update = settings.get("update")
    marker = BASE / "upgrade-status"
    status = json.loads(marker.read_text()) if marker.is_file() else {}
    same_target = bool(update and status.get("target") == update.get("version"))
    if version:
        report = {"version": version}
        if same_target and status.get("error"):
            report["updateError"] = status["error"]
        central_request("/v1/client-status", report)
    if settings.get("sfus"):
        report_sfu_metrics()
    if update and update.get("version") != version:
        wait = 120 if status.get("error") == "busy" else 1800
        if same_target and time.time() - status.get("time", 0) < wait:
            return
        subprocess.run(["systemctl", "start", "--no-block", "meet-site-upgrade.service"], check=True)


if __name__ == "__main__":
    sync()
