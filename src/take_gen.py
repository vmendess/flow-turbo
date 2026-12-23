import json
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "_incoming" / "jeff"))

from motor_turbo_cdp_v2 import (
    CDP_URL_PADRAO,
    _cadenciar_disparo_nao_bloqueante,
    _verificar_saldo,
    _obter_modelos_video_catalogo,
    eval_flow_js_paralelo,
    aguardar_midia_rpc_v2,
)

TAKES_DIR = Path(__file__).resolve().parent.parent / "takes"

PROMPT_BASE = (
    "0s neutro, pisca; 2s vira devagar à esquerda; "
    "4s vira à direita; 6s volta ao centro e inclina levemente. "
    "Selfie de celular na mão, drift sutil, luz indoor suave, micro-movimentos contínuos."
)


def gerar_takes(
    media_id: str,
    persona_id: str,
    n_takes: int = 8,
    cdp_url: str = CDP_URL_PADRAO,
) -> list:
    _verificar_saldo(cdp_url)
    modelos = _obter_modelos_video_catalogo(cdp_url)
    modelo = modelos[0] if modelos else "veo_3_1_i2v_lite_low_priority"

    saida_dir = TAKES_DIR / persona_id
    os.makedirs(saida_dir, exist_ok=True)

    takes = []
    for i in range(n_takes):
        _cadenciar_disparo_nao_bloqueante(2.2)
        prompt = f"{PROMPT_BASE} Take {i+1}."
        res = eval_flow_js_paralelo(
            """async ({ prompt, mediaId, modelo }) => {
                const c = window.__FLOW;
                if (!c || typeof c.generateVideo !== 'function') {
                    return { ok: false, erro: 'FLOW_NAO_INJETADO' };
                }
                const r = await c.generateVideo(prompt, mediaId, '9:16', modelo, null);
                if (r && r.ok && r.uuids && r.uuids.length > 0) {
                    return { ok: true, uuids: r.uuids };
                }
                return { ok: false, raw: r };
            }""",
            {"prompt": prompt, "mediaId": media_id, "modelo": modelo},
            cdp_url=cdp_url,
            timeout_s=120.0,
        )
        if isinstance(res, dict) and res.get("ok") and res.get("uuids"):
            uuids = list(res["uuids"])
            print(f"  [L2] Take {i+1}/{n_takes} UUIDs: {uuids}", flush=True)
            takes.append(uuids)
        elif isinstance(res, dict) and str(res.get("erro") or res.get("raw") or "").upper() in (
            "UNUSUAL_ACTIVITY", "TOO_MUCH_TRAFFIC", "INCOMUM"
        ):
            raise RuntimeError(f"UNUSUAL_ACTIVITY no take {i+1}: {res}")
        else:
            raise RuntimeError(f"Falha take {i+1}: {res}")

    destinos = {}
    for i, uuids in enumerate(takes):
        destino = str(saida_dir / f"take_{i+1:02d}.mp4")
        dl = aguardar_midia_rpc_v2(
            uuids,
            tipo="video",
            destino_arquivo=destino,
            timeout_s=360,
            cdp_url=cdp_url,
        )
        if dl.get("ok") and dl.get("arquivo"):
            destinos[f"take_{i+1:02d}"] = dl["arquivo"]
            print(f"  [L2] Take {i+1} baixado: {dl['arquivo']}", flush=True)
        else:
            print(f"  [L2] Aviso take {i+1} falhou download: {dl}", flush=True)

    return destinos


if __name__ == "__main__":
    media_id = sys.argv[1]
    pid = sys.argv[2] if len(sys.argv) > 2 else "default"
    resultado = gerar_takes(media_id, pid)
    print(json.dumps(resultado, indent=2))
