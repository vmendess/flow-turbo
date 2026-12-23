import base64
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "_incoming" / "jeff"))

from motor_turbo_cdp_v2 import eval_flow_js_paralelo, CDP_URL_PADRAO


def _ler_base64_puro(caminho_jpg: str) -> str:
    with open(caminho_jpg, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return b64


def enviar(caminho_jpg: str, cdp_url: str = CDP_URL_PADRAO) -> str:
    b64 = _ler_base64_puro(caminho_jpg)
    res = eval_flow_js_paralelo(
        """async ({ b64 }) => {
            const c = window.__FLOW;
            if (!c || typeof c.uploadImage !== 'function') {
                return { ok: false, erro: 'FLOW_NAO_INJETADO' };
            }
            const dataUrl = 'data:image/jpeg;base64,' + b64;
            const r = await c.uploadImage(dataUrl);
            if (r && typeof r === 'string' && r.length >= 32) return { ok: true, mediaId: r };
            if (r && r.mediaId) return { ok: true, mediaId: r.mediaId };
            if (r && r.id) return { ok: true, mediaId: r.id };
            return { ok: false, raw: r };
        }""",
        {"b64": b64},
        cdp_url=cdp_url,
        timeout_s=60.0,
    )
    if isinstance(res, dict) and res.get("ok") and res.get("mediaId"):
        mid = str(res["mediaId"]).strip()
        if len(mid) >= 32:
            print(f"  [L1] mediaId: {mid}", flush=True)
            return mid
    raise RuntimeError(f"UPLOAD_SEM_ID_EXATO: {res}")


if __name__ == "__main__":
    caminho = sys.argv[1]
    print(enviar(caminho))
