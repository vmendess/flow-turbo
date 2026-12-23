import os
import platform
import subprocess
import sys
from typing import List, Optional

_ENCODER_CACHE: Optional[List[str]] = None


def _detectar_melhor_encoder_h264() -> List[str]:
    global _ENCODER_CACHE
    if _ENCODER_CACHE is not None:
        return list(_ENCODER_CACHE)

    candidatos: List[tuple] = []
    if sys.platform == "darwin":
        candidatos.append(("h264_videotoolbox", ["-c:v", "h264_videotoolbox", "-b:v", "6M", "-allow_sw", "1"]))
    else:
        candidatos.append(("h264_nvenc", ["-c:v", "h264_nvenc", "-preset", "p1", "-b:v", "6M"]))

    candidatos.append(("libx264", ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20"]))

    for nome, flags in candidatos:
        try:
            cmd_teste = [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.1",
                *flags,
                "-f", "null", "-",
            ]
            r = subprocess.run(cmd_teste, capture_output=True, timeout=8)
            if r.returncode == 0:
                _ENCODER_CACHE = flags
                print(f"  [FFmpeg] Encoder de vídeo selecionado ({platform.system()}): {nome}", flush=True)
                return list(_ENCODER_CACHE)
        except Exception:
            continue

    _ENCODER_CACHE = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20"]
    return list(_ENCODER_CACHE)


def cortar_take_preciso(
    entrada_mp4: str,
    saida_mp4: str,
    fim_s: Optional[float] = None,
    inicio_s: float = 0.05,
) -> str:
    base_cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{inicio_s:.3f}"]
    if fim_s and fim_s > inicio_s + 1.0:
        base_cmd += ["-to", f"{fim_s:.3f}"]

    encoder_flags = _detectar_melhor_encoder_h264()
    cmd = [
        *base_cmd,
        "-i", entrada_mp4,
        *encoder_flags,
        "-an",
        saida_mp4,
    ]
    r = subprocess.run(cmd)
    if r.returncode != 0:
        cmd_cpu = [
            *base_cmd,
            "-i", entrada_mp4,
            "-c:v", "libx264", "-preset", "ultrafast", "-crf", "20",
            "-an",
            saida_mp4,
        ]
        subprocess.run(cmd_cpu, check=True)
    return saida_mp4
