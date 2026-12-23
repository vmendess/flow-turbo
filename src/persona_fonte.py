import os
import sys
import tempfile
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

PERSONAS_DIR = Path(__file__).resolve().parent.parent / "personas"
_MODELO_FD = None


def _detector():
    global _MODELO_FD
    if _MODELO_FD is None:
        model_path = str(Path(__file__).resolve().parent / "face_detection_yunet_2023mar.onnx")
        _MODELO_FD = cv2.FaceDetectorYN.create(
            model=model_path, config="",
            input_size=(320, 320), score_threshold=0.7,
            nms_threshold=0.3, top_k=10,
        )
    return _MODELO_FD


def _baixar_foto(url: str, destino: str) -> str:
    if "?width=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}width=720"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        dados = r.read()
    with open(destino, "wb") as f:
        f.write(dados)
    return destino


def _detectar_rostos(caminho: str) -> int:
    img = cv2.imread(caminho)
    if img is None:
        return 0
    h, w = img.shape[:2]
    detector = _detector()
    detector.setInputSize((w, h))
    _, faces = detector.detect(img)
    if faces is not None:
        return len(faces)
    return 0


def _upscale_2x(entrada: str, saida: str) -> str:
    img = Image.open(entrada)
    w, h = img.size
    img_resized = img.resize((w * 2, h * 2), Image.LANCZOS)
    img_resized.save(saida, quality=95)
    return saida


def processar(url_foto: str, persona_id: str) -> str:
    os.makedirs(PERSONAS_DIR / persona_id, exist_ok=True)
    tmp = os.path.join(tempfile.gettempdir(), f"persona_{persona_id}_raw.jpg")
    _baixar_foto(url_foto, tmp)
    rostos = _detectar_rostos(tmp)
    if rostos != 1:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError(
            f"ESPERADO_1_ROSTO_ENCONTRADO_{rostos}"
        )
    destino = str(PERSONAS_DIR / persona_id / "fonte.jpg")
    _upscale_2x(tmp, destino)
    if os.path.exists(tmp):
        os.remove(tmp)
    img_final = Image.open(destino)
    w, h = img_final.size
    print(f"  [L0] fonte.jpg salvo: {destino} ({w}x{h})", flush=True)
    return destino


if __name__ == "__main__":
    url = sys.argv[1]
    pid = sys.argv[2] if len(sys.argv) > 2 else "default"
    processar(url, pid)
