import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "packages" / "_incoming" / "jeff"))

from pos_producao_gpu import cortar_take_preciso, _detectar_melhor_encoder_h264

TAKES_DIR = Path(__file__).resolve().parent.parent / "takes"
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


def _motion_score(caminho: str, amostras: int = 30) -> float:
    cap = cv2.VideoCapture(caminho)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total < 5:
        cap.release()
        return 0.0
    step = max(1, total // amostras)
    frames = []
    for i in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if ret:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            frames.append(gray)
    cap.release()
    if len(frames) < 3:
        return 0.0
    diffs = []
    for i in range(1, len(frames)):
        diff = cv2.norm(frames[i], frames[i - 1], cv2.NORM_L2)
        diffs.append(diff)
    return float(np.mean(diffs)) if diffs else 0.0


def _rosto_deformado_ratio(caminho: str) -> float:
    cap = cv2.VideoCapture(caminho)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    if total < 5:
        cap.release()
        return 1.0
    step = max(1, total // 20)
    detector = _detector()
    sem_rosto = 0
    count = 0
    for i in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ret, frame = cap.read()
        if ret:
            h, w = frame.shape[:2]
            detector.setInputSize((w, h))
            _, faces = detector.detect(frame)
            if faces is None or len(faces) == 0:
                sem_rosto += 1
            count += 1
    cap.release()
    return sem_rosto / max(count, 1)


def curar(persona_id: str, takes: dict) -> list:
    saida_dir = TAKES_DIR / persona_id
    os.makedirs(saida_dir, exist_ok=True)

    if not takes:
        raise RuntimeError("NENHUM_TAKE_PARA_CURAR")

    scores = {}
    for key, path in takes.items():
        if not os.path.exists(path):
            continue
        motion = _motion_score(path)
        deformado = _rosto_deformado_ratio(path)
        if deformado > 0.3:
            print(f"  [L3] {key}: descartado (deformado {deformado:.0%})", flush=True)
            continue
        score = motion * (1 - deformado)
        scores[key] = {"path": path, "score": score, "motion": motion, "deformado": deformado}
        print(f"  [L3] {key}: motion={motion:.1f} deformado={deformado:.0%} score={score:.1f}", flush=True)

    ordenados = sorted(scores.items(), key=lambda x: x[1]["score"], reverse=True)
    selecionados = ordenados[:2]

    if not selecionados:
        raise RuntimeError("NENHUM_TAKE_APROVADO")

    resultados = []
    encoder = _detectar_melhor_encoder_h264()
    for key, info in selecionados:
        entrada = info["path"]
        saida = str(saida_dir / f"{key}_curado.mp4")
        cortar_take_preciso(entrada, saida, fim_s=8.0)
        resultados.append(saida)
        print(f"  [L3] Curado: {saida}", flush=True)

    return resultados


if __name__ == "__main__":
    import json
    pid = sys.argv[1]
    takes_json = sys.argv[2]
    takes = json.loads(takes_json)
    res = curar(pid, takes)
    print(json.dumps(res, indent=2))
