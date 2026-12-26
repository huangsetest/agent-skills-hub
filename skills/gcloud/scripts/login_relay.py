#!/usr/bin/env python3
"""Relay `gcloud auth login --no-launch-browser` for non-interactive agent tools.

Usage:
    python login_relay.py --work-dir <temp-dir>

Files written in <temp-dir>:
    url.txt      OAuth URL to send to the user
    status.txt   current state (WAITING_FOR_CODE / DONE exit=0 / ...)
    output.log   gcloud output (debug only; delete after use)
    done.txt     written after gcloud exits

Flow:
    1. Start this script as a background task.
    2. Send the contents of url.txt to the user.
    3. Write the user's authorization code to <temp-dir>/code.txt.
    4. This script feeds the code to gcloud, deletes code.txt, and writes done.txt.

The authorization code is never printed and is deleted immediately after use.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path


def resolve_gcloud():
    exe = shutil.which("gcloud")
    if not exe:
        raise SystemExit("gcloud not found in PATH; install Google Cloud SDK first")

    env = os.environ.copy()
    env["PYTHONUNBUFFERED"] = "1"
    env["CLOUDSDK_CORE_DISABLE_COLOR"] = "true"

    # On Windows, calling gcloud.cmd through cmd.exe is fragile with paths that
    # contain spaces. Call the bundled gcloud.py with the current Python instead.
    if os.name == "nt" and exe.lower().endswith((".cmd", ".bat")):
        root = Path(exe).resolve().parent.parent
        gcloud_py = root / "lib" / "gcloud.py"
        if not gcloud_py.exists():
            raise SystemExit("gcloud.py not found next to gcloud.cmd")
        env.setdefault("CLOUDSDK_PYTHON", sys.executable)
        return [sys.executable, str(gcloud_py), "auth", "login", "--no-launch-browser"], env

    return [exe, "auth", "login", "--no-launch-browser"], env


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work-dir", required=True)
    args = parser.parse_args()

    work = Path(args.work_dir).expanduser().resolve()
    work.mkdir(parents=True, exist_ok=True)
    for name in ("url.txt", "status.txt", "output.log", "done.txt", "code.txt"):
        p = work / name
        if p.exists():
            p.unlink()

    cmd, env = resolve_gcloud()
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        bufsize=0,
    )

    state = {"buf": b"", "url": None}

    def reader():
        with open(work / "output.log", "ab", buffering=0) as log:
            while True:
                chunk = proc.stdout.read(256)
                if not chunk:
                    break
                log.write(chunk)
                state["buf"] += chunk
                if state["url"] is None:
                    cleaned = re.sub(rb"\x1b\[[0-9;]*m", b"", state["buf"])
                    # Wait for whitespace after the URL so a chunk boundary
                    # cannot truncate the OAuth URL.
                    m = re.search(rb"https://accounts\.google\.com/\S+(?=\s)", cleaned)
                    if m:
                        url = m.group(0).decode("utf-8", "replace")
                        state["url"] = url
                        (work / "url.txt").write_text(url, encoding="utf-8")

    threading.Thread(target=reader, daemon=True).start()

    deadline = time.time() + 40
    while time.time() < deadline:
        if state["url"] is not None:
            break
        if proc.poll() is not None:
            time.sleep(0.5)
            break
        time.sleep(0.2)

    if state["url"] is None:
        (work / "status.txt").write_text("NO_URL exit=%s" % proc.poll(), encoding="utf-8")
        if proc.poll() is None:
            proc.kill()
        return 2

    (work / "status.txt").write_text("WAITING_FOR_CODE", encoding="utf-8")
    print("WAITING_FOR_CODE", flush=True)

    code_file = work / "code.txt"
    while True:
        if code_file.exists():
            code = code_file.read_text(encoding="utf-8-sig").strip()
            try:
                code_file.unlink()
            except OSError:
                pass
            if code:
                proc.stdin.write((code + "\n").encode("utf-8"))
                proc.stdin.flush()
                break
        if proc.poll() is not None:
            (work / "status.txt").write_text(
                "EXITED_BEFORE_CODE exit=%s" % proc.returncode, encoding="utf-8"
            )
            return 3
        time.sleep(0.3)

    try:
        rc = proc.wait(timeout=180)
    except subprocess.TimeoutExpired:
        (work / "status.txt").write_text("TIMEOUT_AFTER_CODE", encoding="utf-8")
        proc.kill()
        return 4

    (work / "done.txt").write_text("EXIT=%s" % rc, encoding="utf-8")
    (work / "status.txt").write_text("DONE exit=%s" % rc, encoding="utf-8")
    print("DONE exit=%s" % rc, flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
