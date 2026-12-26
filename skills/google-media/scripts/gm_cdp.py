#!/usr/bin/env python3
"""Minimal CDP client (stdlib only) for the single already-logged-in browser.

Never launches a browser, never prints cookies/tokens, never starts a second
Chrome instance. Connects to ONE CDP endpoint (default 127.0.0.1:9222) and
opens one page at a time for each task.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import socket
import struct
import time
import urllib.parse
import urllib.request
from pathlib import Path

CDP_URL = os.environ.get("GM_CDP_URL", "http://127.0.0.1:9222").rstrip("/")
OUTPUT_DIR = Path(os.environ.get("GM_OUTPUT_DIR", "outputs")).resolve()


class StopAndAskUser(RuntimeError):
    """Raised when the agent must stop and hand control back to the user."""


# --- Blocker detection (safety rails) -------------------------------------
# Order matters: verification / risk control / billing / quota are checked
# before any other page state. We never try to solve or bypass any of them.
BLOCK_RULES = [
    (
        "CAPTCHA_OR_VERIFICATION",
        re.compile(
            r"verify you are human|are you a robot|captcha|recaptcha|hcaptcha|"
            r"完成验证|请验证|安全验证|二次验证|two[- ]step verification|"
            r"verify it's you|confirm it's you|unusual traffic|"
            r"sign in to continue|please sign in|重新登录|登录以继续",
            re.I,
        ),
        "检测到验证码 / 二次验证 / 登录态失效，已停止。请你在浏览器里手动处理，处理后重新运行；本 skill 不会尝试绕过。",
    ),
    (
        "QUOTA_EXHAUSTED",
        re.compile(
            r"out of credits|no credits|daily limit|limit reached|quota exceeded|"
            r"usage limit|too many requests|try again later|rate limit|"
            r"额度已用完|今日额度|已达上限|超出限额|免费额度|"
            r"resource_exhausted|429",
            re.I,
        ),
        "免费额度已用完或触发限额，已停止。不重试、不刷量、不购买任何额度。",
    ),
    (
        "BILLING_OR_UPGRADE",
        re.compile(
            r"upgrade to|buy credits|purchase credits|add credits|subscribe|"
            r"billing|payment method|start free trial|google ai pro|google ai ultra|"
            r"升级套餐|购买抵用金|开通会员|订阅",
            re.I,
        ),
        "页面出现付费/升级入口，已停止（本 skill 严禁开通结算、订阅或购买积分）。",
    ),
    (
        "REGION_BLOCKED",
        re.compile(
            r"not available in your country|unsupported country|"
            r"在你所在的国家/地区不可用|所在地区暂不支持",
            re.I,
        ),
        "Google Flow 判定当前出口地区不可用。请启用你自己的代理（本机 127.0.0.1:10808）后重试；本 skill 不自动修改系统设置。",
    ),
]


def check_blockers(text: str) -> None:
    """Raise StopAndAskUser if the page shows any stop condition."""
    if not text:
        return
    for kind, pattern, msg in BLOCK_RULES:
        # BILLING_OR_UPGRADE is only a blocker when it is an actionable prompt,
        # not a static "Upgrade" menu item that Flow always renders.
        m = pattern.search(text)
        if not m:
            continue
        snippet = text[max(0, m.start() - 80) : m.end() + 120].replace("\n", " ")
        if kind == "BILLING_OR_UPGRADE" and len(text) > 400:
            # Flow's homepage always has a static "Upgrade" carousel card.
            # Only stop on a sentence-level paywall, not a lone nav label.
            if not re.search(
                r"(upgrade to|buy credits|purchase credits|add credits|subscribe|"
                r"billing|payment method|start free trial|升级套餐|购买抵用金|开通会员|订阅)",
                snippet,
                re.I,
            ):
                continue
        raise StopAndAskUser(f"[{kind}] {msg}\n页面片段: ...{snippet}...")


def _open_http(method: str, url: str, data: bytes | None = None, timeout: int = 10):
    req = urllib.request.Request(url, data=data, method=method)
    # Bypass environment proxy for localhost (critical on this machine).
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        return resp.read()


def cdp_alive(base: str = CDP_URL) -> bool:
    try:
        json.loads(_open_http("GET", base + "/json/version", timeout=3))
        return True
    except Exception:
        return False


class CDP:
    """One websocket connection to one page target."""

    def __init__(self, base: str = CDP_URL):
        if not cdp_alive(base):
            raise StopAndAskUser(
                f"未检测到已登录的调试浏览器 ({base})。\n"
                "Windows 本机：使用 9222 调试 Chrome（C:\\ChromeDebugTmp）；"
                "Linux 沙箱：先运行 google-browser skill 的 `bash scripts/gb.sh start`。\n"
                "本 skill 不会自己启动第二个浏览器实例。"
            )
        self.base = base
        self.target_id: str | None = None
        self._ws = None
        self._seq = 0
        self._buf = b""

    # -- targets -----------------------------------------------------------
    def targets(self) -> list[dict]:
        return json.loads(_open_http("GET", self.base + "/json/list"))

    def new_tab(self, url: str) -> str:
        q = urllib.parse.quote(url, safe="")
        raw = _open_http("PUT", self.base + "/json/new?" + q)
        info = json.loads(raw)
        self.target_id = info["id"]
        self._connect(info["webSocketDebuggerUrl"])
        return self.target_id

    def attach(self, target_id: str | None = None):
        pages = [t for t in self.targets() if t.get("type") == "page"]
        if target_id:
            pages = [t for t in pages if t["id"].startswith(target_id)]
        if not pages:
            raise RuntimeError("没有可用的 page target")
        self.target_id = pages[0]["id"]
        self._connect(pages[0]["webSocketDebuggerUrl"])

    def close_tab(self, target_id: str | None = None):
        tid = target_id or self.target_id
        if tid:
            try:
                _open_http("GET", f"{self.base}/json/close/{tid}")
            except Exception:
                pass
            if tid == self.target_id:
                self._disconnect()
                self.target_id = None

    # -- minimal RFC6455 websocket (no Origin header -> avoids 403) --------
    def _connect(self, ws_url: str, timeout: int = 20):
        u = urllib.parse.urlparse(ws_url)
        host = u.hostname or "127.0.0.1"
        port = u.port or 80
        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + (("?" + u.query) if u.query else "")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self._sock.sendall(req.encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise RuntimeError("CDP websocket 握手失败")
            head += chunk
        header, _, extra = head.partition(b"\r\n\r\n")
        if b"101" not in header.split(b"\r\n")[0]:
            raise RuntimeError("CDP websocket 拒绝连接: " + header.decode(errors="replace")[:200])
        self._buf = extra
        self._ws = True

    def _disconnect(self):
        try:
            self._sock.close()
        except Exception:
            pass
        self._ws = None

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(max(65536, n - len(self._buf)))
            if not chunk:
                raise RuntimeError("CDP websocket 已关闭")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send_frame(self, payload: bytes, opcode: int = 0x1):
        mask = os.urandom(4)
        n = len(payload)
        if n < 126:
            hdr = bytes([0x80 | opcode, 0x80 | n])
        elif n < 65536:
            hdr = bytes([0x80 | opcode, 0x80 | 126]) + struct.pack("!H", n)
        else:
            hdr = bytes([0x80 | opcode, 0x80 | 127]) + struct.pack("!Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        self._sock.sendall(hdr + mask + masked)

    def _recv_message(self) -> str:
        chunks = []
        while True:
            b1, b2 = self._read_exact(2)
            opcode = b1 & 0x0F
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if (b2 & 0x80) else None
            data = self._read_exact(length)
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:  # ping -> pong
                self._send_frame(data, opcode=0xA)
                continue
            if opcode == 0x8:
                raise RuntimeError("CDP websocket closed by browser")
            if opcode in (0x1, 0x0, 0x2):
                chunks.append(data)
                if b1 & 0x80:  # FIN
                    return b"".join(chunks).decode("utf-8", errors="replace")

    # -- CDP commands ------------------------------------------------------
    def send(self, method: str, params: dict | None = None, timeout: int = 30) -> dict:
        self._seq += 1
        sid = self._seq
        self._send_frame(json.dumps({"id": sid, "method": method, "params": params or {}}).encode())
        deadline = time.monotonic() + timeout
        old = self._sock.gettimeout()
        while True:
            remain = deadline - time.monotonic()
            if remain <= 0:
                raise TimeoutError(f"CDP 超时: {method}")
            self._sock.settimeout(min(remain, 20))
            try:
                msg = json.loads(self._recv_message())
            finally:
                self._sock.settimeout(old)
            if msg.get("id") == sid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error']}")
                return msg.get("result", {})

    def evaluate(self, expression: str, await_promise: bool = False, timeout: int = 30):
        r = self.send(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
            timeout=timeout,
        )
        if "exceptionDetails" in r:
            raise RuntimeError("页面 JS 异常: " + json.dumps(r["exceptionDetails"], ensure_ascii=False)[:300])
        return r.get("result", {}).get("value")

    def page_text(self, limit: int = 4000) -> str:
        return self.evaluate(f"document.body ? document.body.innerText.slice(0,{limit}) : ''") or ""

    def bring_to_front(self):
        self.send("Page.bringToFront")

    def insert_text(self, text: str):
        self.send("Input.insertText", {"text": text})

    def click_selector(self, selector: str, index: int = 0):
        """Click via real mouse events (Angular/Material ignore synthetic .click())."""
        js = (
            "(function(){var e=document.querySelectorAll(" + json.dumps(selector) + ")["
            + str(index) + "];if(!e)return null;e.scrollIntoView({block:'center'});"
            "var r=e.getBoundingClientRect();"
            "return JSON.stringify({x:r.x+r.width/2,y:r.y+r.height/2,disabled:!!e.disabled});})()"
        )
        raw = self.evaluate(js)
        if not raw:
            return False
        pos = json.loads(raw)
        if pos["disabled"]:
            return False
        x, y = pos["x"], pos["y"]
        for typ in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.send("Input.dispatchMouseEvent", {"type": typ, "x": x, "y": y, "button": "left", "clickCount": 1})
        return True

    def screenshot(self, path: str | Path):
        r = self.send("Page.captureScreenshot", {"format": "png", "captureBeyondViewport": True})
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(base64.b64decode(r["data"]))
        return str(p)

    def fetch_as_base64(self, url: str) -> tuple[str, str]:
        """Fetch a same-origin media URL using the page's own session (no cookie export)."""
        js = (
            "(async function(){const r=await fetch(" + json.dumps(url) + ");"
            "if(!r.ok)throw new Error('HTTP '+r.status);const b=await r.arrayBuffer();"
            "const u=new Uint8Array(b);let s='';"
            "for(let k=0;k<u.length;k+=8192)s+=String.fromCharCode(...u.subarray(k,k+8192));"
            "return JSON.stringify({mime:r.headers.get('content-type')||'',b64:btoa(s)});})()"
        )
        raw = self.evaluate(js, await_promise=True, timeout=60)
        d = json.loads(raw)
        return d["mime"], d["b64"]


# -- output helpers --------------------------------------------------------
def save_bytes(data: bytes, mime: str, prefix: str, out_dir: Path | None = None) -> Path:
    dest = (out_dir or OUTPUT_DIR).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    ext = {
        "image/png": ".png",
        "image/jpeg": ".jpg",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "audio/wav": ".wav",
        "audio/mpeg": ".mp3",
        "audio/webm": ".webm",
        "audio/mp4": ".m4a",
        "audio/ogg": ".ogg",
    }.get((mime or "").split(";")[0].strip().lower())
    if not ext:
        ext = ".png" if (mime or "").startswith("image/") else ".bin"
    stamp = time.strftime("%Y%m%d-%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", prefix)[:40].strip("_") or "media"
    path = dest / f"{stamp}_{safe}{ext}"
    n = 1
    while path.exists():
        path = dest / f"{stamp}_{safe}_{n}{ext}"
        n += 1
    path.write_bytes(data)
    return path


def dump_screenshot_on_stop(cdp: CDP, label: str):
    """Save a diagnostic screenshot to outputs/ when stopping for the user."""
    try:
        p = OUTPUT_DIR / f"STOP_{label}_{time.strftime('%Y%m%d-%H%M%S')}.png"
        cdp.screenshot(p)
        return str(p)
    except Exception:
        return None
