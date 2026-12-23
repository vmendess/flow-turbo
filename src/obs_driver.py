import base64
import hashlib
import json
import os
import time
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
load_dotenv()

import websocket

OBS_HOST = os.environ.get("OBS_WS_HOST", "127.0.0.1")
OBS_PORT = int(os.environ.get("OBS_WS_PORT", "4455"))
OBS_PASSWORD = os.environ.get("OBS_WS_PASSWORD", "")
SCENE_NAME = "FlowCam"
INPUT_NAME = "FlowMedia"


def _obs_auth(challenge: str, salt: str, password: str) -> str:
    sha256 = hashlib.sha256((password + salt).encode()).digest()
    b64_secret = base64.b64encode(sha256).decode()
    sha256_final = hashlib.sha256((b64_secret + challenge).encode()).digest()
    return base64.b64encode(sha256_final).decode()


class OBSDriver:
    def __init__(self):
        self._ws: Optional[websocket.WebSocket] = None
        self._req_id = 0

    def _conectar(self):
        url = f"ws://{OBS_HOST}:{OBS_PORT}"
        ws = websocket.create_connection(url, timeout=10)
        data = ws.recv()
        msg = json.loads(data)
        if msg.get("op") != 0:
            raise RuntimeError(f"Esperado op=0 (Hello), recebido: {msg}")
        d = msg.get("d", {})
        rpc_version = d.get("rpcVersion", 1)
        identify = {
            "op": 1,
            "d": {
                "rpcVersion": rpc_version,
            },
        }
        auth = d.get("authentication")
        if OBS_PASSWORD and auth:
            challenge = auth.get("challenge", "")
            salt = auth.get("salt", "")
            identify["d"]["authentication"] = _obs_auth(challenge, salt, OBS_PASSWORD)
        ws.send(json.dumps(identify))
        data = ws.recv()
        resp = json.loads(data)
        if resp.get("op") != 2:
            raise RuntimeError(f"Falha autenticação OBS: {resp}")
        self._ws = ws

    def _request(self, request_type: str, request_data: Optional[dict] = None) -> dict:
        if not self._ws:
            self._conectar()
        self._req_id += 1
        payload = {
            "op": 6,
            "d": {
                "requestType": request_type,
                "requestId": str(self._req_id),
            },
        }
        if request_data:
            payload["d"]["requestData"] = request_data
        self._ws.send(json.dumps(payload))
        raw = self._ws.recv()
        msg = json.loads(raw)
        if msg.get("op") != 7:
            raise RuntimeError(f"Esperado op=7, recebido: {json.dumps(msg)[:200]}")
        d = msg.get("d", {})
        status = d.get("requestStatus", {})
        if not status.get("result"):
            comment = status.get("comment", "")
            code = status.get("code", "")
            if code == 601:
                return d
            if code != 100 and code != 0:
                raise RuntimeError(f"Request {request_type} falhou: code={code} comment={comment}")
        return d

    def _garantir_cena(self):
        r = self._request("GetSceneList")
        scenes = r.get("responseData", {}).get("scenes", [])
        nomes = [s["sceneName"] for s in scenes]
        if SCENE_NAME not in nomes:
            self._request("CreateScene", {"sceneName": SCENE_NAME})

    def _garantir_input(self):
        r = self._request("GetInputList")
        inputs = r.get("responseData", {}).get("inputs", [])
        nomes = [i["inputName"] for i in inputs]
        if INPUT_NAME not in nomes:
            self._request(
                "CreateInput",
                {
                    "sceneName": SCENE_NAME,
                    "inputName": INPUT_NAME,
                    "inputKind": "ffmpeg_source",
                    "inputSettings": {
                        "looping": True,
                        "restart_on_activate": True,
                        "clear_on_media_end": False,
                    },
                    "sceneItemEnabled": True,
                },
            )

    def _configurar_cena(self):
        r = self._request("GetSceneList")
        cena_atual = r.get("responseData", {}).get("currentProgramSceneName")
        if cena_atual != SCENE_NAME:
            self._request("SetCurrentProgramScene", {"sceneName": SCENE_NAME})

    def start(self, caminho_mp4: str) -> None:
        self._conectar()
        self._garantir_cena()
        self._garantir_input()
        self._configurar_cena()
        caminho_abs = str(Path(caminho_mp4).resolve())
        self._request(
            "SetInputSettings",
            {
                "inputName": INPUT_NAME,
                "inputSettings": {
                    "local_file": caminho_abs,
                    "looping": True,
                    "restart_on_activate": True,
                },
                "overlay": True,
            },
        )
        self._request("SetVideoSettings", {
            "baseWidth": 720,
            "baseHeight": 1280,
            "outputWidth": 720,
            "outputHeight": 1280,
            "fpsNumerator": 30,
            "fpsDenominator": 1,
        })
        self._request("StartVirtualCam")
        print(f"  [L4] OBS: {caminho_abs} em cena {SCENE_NAME} com virtual cam ligada (720x1280)", flush=True)

    def stop(self) -> None:
        try:
            self._request("StopVirtualCam")
        except Exception:
            pass
        if self._ws:
            self._ws.close()
            self._ws = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.stop()


if __name__ == "__main__":
    import sys
    cmd = sys.argv[1]
    with OBSDriver() as obs:
        if cmd == "start":
            obs.start(sys.argv[2])
        elif cmd == "stop":
            obs.stop()
