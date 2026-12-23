import base64
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from persona_browser import start as browser_start, stop as browser_stop, grant_camera


def _cdp(ws_url: str, method: str, params: dict = None, timeout: float = 30.0) -> dict:
    import websocket as _ws
    ws = _ws.create_connection(ws_url, timeout=timeout, suppress_origin=True)
    try:
        rid = int(time.time() * 1000) % 1000000
        ws.send(json.dumps({"id": rid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(ws.recv())
            if msg.get("id") == rid:
                return msg.get("result", {})
    finally:
        ws.close()


def _selecionar_obs_virtual_cam(ws_url: str) -> bool:
    js = """(async () => {
        try {
            const devices = await navigator.mediaDevices.enumerateDevices();
            const videoDevices = devices.filter(d => d.kind === 'videoinput');
            const obsCam = videoDevices.find(d =>
                d.label.toLowerCase().includes('obs') ||
                d.label.toLowerCase().includes('virtual')
            );
            if (!obsCam) {
                return { ok: false, erro: 'OBS_VIRTUAL_CAM_NAO_ENCONTRADA', devices: videoDevices.map(d => d.label) };
            }
            const stream = await navigator.mediaDevices.getUserMedia({ video: true });
            const track = stream.getVideoTracks()[0];
            const settings = track.getSettings();
            return { ok: true, deviceLabel: obsCam.label, width: settings.width, height: settings.height };
        } catch (err) {
            return { ok: false, erro: String(err) };
        }
    })()"""
    try:
        res = _cdp(ws_url, "Runtime.evaluate", {
            "expression": js,
            "awaitPromise": True,
            "returnByValue": True,
        }, timeout=30)
        result = res.get("result", {})
        val = result.get("value") if isinstance(result, dict) else None
        if isinstance(val, dict) and val.get("ok"):
            print(f"  [L5] Câmera selecionada: {val.get('deviceLabel')} {val.get('width')}x{val.get('height')}", flush=True)
            return True
        exc = result.get("exceptionDetails")
        if exc:
            print(f"  [L5] Excecao JS: {exc.get('text', '')} {exc.get('exception', {}).get('description', '')[:200]}", flush=True)
        else:
            print(f"  [L5] Falha camera: {val}", flush=True)
        return False
    except Exception as e:
        print(f"  [L5] Erro: {e}", flush=True)
        return False


def verificar(persona_id: str, driver: str = "", perfil_id: str = "") -> dict:
    if not driver:
        import sqlite3
        con = sqlite3.connect(str(Path(__file__).resolve().parent.parent / "flow.db"))
        row = con.execute("SELECT driver, perfil_id FROM persona WHERE id=?", (persona_id,)).fetchone()
        con.close()
        if row:
            driver, perfil_id = row[0] or "", row[1] or ""
    if not driver:
        driver = "chrome_local"
    start_id = perfil_id if driver == "dolphin" else persona_id
    info = browser_start(start_id, driver=driver)
    ws_url = info["ws_endpoint"]

    try:
        _cdp(ws_url, "Page.enable", {}, timeout=10)
        _cdp(ws_url, "Page.navigate", {"url": "https://www.facebook.com/"}, timeout=30)
        time.sleep(5)

        ok = _selecionar_obs_virtual_cam(ws_url)

        screenshot_b64 = None
        try:
            import websocket as _ws
            sws = _ws.create_connection(ws_url, timeout=10, suppress_origin=True)
            rid = int(time.time() * 1000) % 1000000
            sws.send(json.dumps({"id": rid, "method": "Page.captureScreenshot", "params": {"format": "jpeg", "quality": 70}}))
            raw = sws.recv()
            msg = json.loads(raw)
            data = msg.get("result", {}).get("data", "")
            if data:
                screenshot_b64 = data
            sws.close()
        except Exception:
            pass

        return {
            "aprovado": ok,
            "screenshot_base64": screenshot_b64,
            "persona_id": persona_id,
        }
    finally:
        browser_stop(start_id)


if __name__ == "__main__":
    pid = sys.argv[1] if len(sys.argv) > 1 else "default"
    resultado = verificar(pid)
    print(json.dumps(resultado, indent=2))
