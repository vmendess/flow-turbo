import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv
load_dotenv()

PERFIS_DIR = Path(__file__).resolve().parent.parent / "perfis"
PERSONA_DRIVER = os.environ.get("PERSONA_DRIVER", "chrome_local")

DOLPHIN_API = os.environ.get("DOLPHIN_API", "http://localhost:3001")
DOLPHIN_TOKEN = os.environ.get("DOLPHIN_TOKEN", "")

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")

STEALTH_JS = """
Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
Object.defineProperty(navigator, 'languages',
  {get: () => ['pt-BR','pt','en-US','en']});
Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
"""

_processes: dict = {}


def _proxy_dict(raw: str) -> dict:
    if "://" not in raw:
        raw = "http://" + raw
    u = urlparse(raw)
    d = {"server": "%s://%s:%s" % (u.scheme, u.hostname, u.port)}
    if u.username:
        d["username"] = u.username
        d["password"] = u.password or ""
    return d


def _porta_livre(start: int = 9300) -> int:
    for port in range(start, 65535):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(0.3)
        result = sock.connect_ex(("127.0.0.1", port))
        sock.close()
        if result != 0:
            return port
    raise RuntimeError("SEM_PORTA_LIVRE")


def _chrome_path() -> str:
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expanduser(r"~\AppData\Local\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    raise RuntimeError("CHROME_NAO_ENCONTRADO")


def grant_camera(page):
    origins = [
        "https://www.facebook.com",
        "https://www.messenger.com",
        "https://facebook.com",
    ]
    for origin in origins:
        try:
            page.context.grant_permissions(permissions=["camera", "microphone"], origin=origin)
        except Exception:
            pass
    try:
        page.evaluate(
            """() => {
                navigator.mediaDevices.getUserMedia = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
                return true;
            }"""
        )
    except Exception:
        pass


# ---- chrome_local adapter ----


def _chrome_local_start(persona_id: str, proxy: Optional[str] = None) -> dict:
    user_data = PERFIS_DIR / persona_id
    user_data.mkdir(parents=True, exist_ok=True)
    _chrome_local_stop(persona_id)
    for f in ["lockfile", "SingletonLock", "SingletonSocket"]:
        p = user_data / f
        if p.exists():
            p.unlink(missing_ok=True)
    port = _porta_livre(9300)
    cmd = [
        _chrome_path(),
        f"--user-data-dir={user_data}",
        f"--remote-debugging-port={port}",
        "--no-first-run",
        "--no-default-browser-check",
        "--use-fake-ui-for-media-stream",
        "--disable-background-networking",
        "--disable-sync",
        f"--window-size=720,1280",
    ]
    if proxy:
        cmd.append(f"--proxy-server={proxy}")
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )
    ws_url = None
    for _ in range(30):
        time.sleep(0.5)
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/json/list")
            with urllib.request.urlopen(req, timeout=2) as r:
                tabs = json.loads(r.read())
            for t in tabs:
                if t.get("type") == "page":
                    ws_url = t.get("webSocketDebuggerUrl")
                    if ws_url:
                        break
            if ws_url:
                break
        except Exception:
            pass
    if not ws_url:
        proc.kill()
        raise RuntimeError(f"CHROME_LOCAL_SEM_WS_APOS_15S porta={port}")
    _processes[persona_id] = {"pid": proc.pid, "port": port}
    print(f"  [persona_browser] chrome_local {persona_id} porta={port} pid={proc.pid}", flush=True)
    return {"ws_endpoint": ws_url, "adapter": "chrome_local", "pid": proc.pid, "port": port}


def _chrome_local_stop(persona_id: str):
    info = _processes.pop(persona_id, None)
    if info and info.get("pid"):
        try:
            if sys.platform == "win32":
                subprocess.run(["taskkill", "/F", "/PID", str(info["pid"])], capture_output=True, timeout=5)
            else:
                os.kill(info["pid"], signal.SIGTERM)
        except Exception:
            pass
    import time
    time.sleep(1)
    user_data = PERFIS_DIR / persona_id
    if user_data.exists():
        for f in ["lockfile", "SingletonLock", "SingletonSocket", "SingletonCookie"]:
            p = user_data / f
            if p.exists():
                try:
                    p.unlink(missing_ok=True)
                except Exception:
                    pass


# ---- dolphin adapter ----


class PlanoFreeDolphin(RuntimeError):
    pass


def _dolphin_auth():
    url = f"{DOLPHIN_API}/v1.0/auth/login-with-token"
    body = json.dumps({"token": DOLPHIN_TOKEN}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            resp = json.loads(r.read())
        if resp.get("success") is not True:
            raise RuntimeError(f"Dolphin auth falhou: {resp}")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Dolphin auth HTTP {e.code}: {e.read().decode()[:200]}")


def _dolphin_start(persona_id: str, proxy: Optional[str] = None) -> dict:
    _dolphin_auth()
    url = f"{DOLPHIN_API}/v1.0/browser_profiles/{persona_id}/start?automation=true"
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        if e.code == 402 or "free" in body.lower() or "plan" in body.lower():
            raise PlanoFreeDolphin(
                "Dolphin free plan nao suporta automation. "
                "Atualize para Starter+ ou use PERSONA_DRIVER=chrome_local"
            )
        raise RuntimeError(f"Dolphin start HTTP {e.code}: {body[:200]}")
    if not resp.get("success"):
        raise RuntimeError(f"Dolphin start falhou: {resp}")
    automation = resp.get("automation", {})
    port = automation.get("port")
    ws_path = automation.get("wsEndpoint")
    if not port or not ws_path:
        raise RuntimeError(f"Dolphin sem port/wsEndpoint: {resp}")
    ws_url = f"ws://127.0.0.1:{port}{ws_path}"
    _processes[persona_id] = {"port": port}
    print(f"  [persona_browser] dolphin {persona_id} port={port}", flush=True)
    return {"ws_endpoint": ws_url, "adapter": "dolphin", "pid": None, "port": port}


def _dolphin_stop(persona_id: str):
    _dolphin_auth()
    url = f"{DOLPHIN_API}/v1.0/browser_profiles/{persona_id}/stop"
    try:
        req = urllib.request.Request(url)
        urllib.request.urlopen(req, timeout=10)
    except Exception:
        pass
    _processes.pop(persona_id, None)


# ---- public interface ----


def start_pw(persona_id: str, fresh: bool = False) -> str:
    from playwright.sync_api import sync_playwright
    user_data = PERFIS_DIR / persona_id
    if fresh and user_data.exists():
        import shutil
        shutil.rmtree(str(user_data))
    user_data.mkdir(parents=True, exist_ok=True)
    context = None
    try:
        pw = sync_playwright().start()
        kw = dict(
            headless=False,
            locale="pt-BR",
            timezone_id="America/Sao_Paulo",
            viewport={"width": 1366, "height": 768},
            user_agent=UA,
            args=["--disable-blink-features=AutomationControlled"],
        )
        proxy_raw = os.environ.get("PROXY_URL", "").strip()
        if proxy_raw:
            kw["proxy"] = _proxy_dict(proxy_raw)
        context = pw.chromium.launch_persistent_context(str(user_data), **kw)
        context.add_init_script(STEALTH_JS)
        page = context.pages[0] if context.pages else context.new_page()
        _processes[persona_id] = {"pw": pw, "context": context}
        return page
    except Exception:
        if context:
            try:
                context.close()
            except Exception:
                pass
        if pw:
            try:
                pw.stop()
            except Exception:
                pass
        raise


def stop_pw(persona_id: str):
    info = _processes.pop(persona_id, None)
    if info:
        try:
            info["context"].close()
        except Exception:
            pass
        try:
            info["pw"].stop()
        except Exception:
            pass


def start(persona_id: str, proxy: Optional[str] = None, driver: str = "") -> dict:
    if not driver:
        driver = os.environ.get("PERSONA_DRIVER", "chrome_local")
    if driver == "dolphin":
        return _dolphin_start(persona_id, proxy)
    return _chrome_local_start(persona_id, proxy)


def stop(persona_id: str):
    driver = os.environ.get("PERSONA_DRIVER", "chrome_local")
    if driver == "dolphin":
        _dolphin_stop(persona_id)
    else:
        _chrome_local_stop(persona_id)
    _processes.pop(persona_id, None)
