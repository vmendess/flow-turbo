import json, websocket, base64, hashlib, os
from dotenv import load_dotenv
load_dotenv()

OBS_PASSWORD = os.environ.get("OBS_WS_PASSWORD", "")

ws = websocket.create_connection("ws://127.0.0.1:4455", timeout=5)
hello = json.loads(ws.recv())
d = hello["d"]
challenge = d["authentication"]["challenge"]
salt = d["authentication"]["salt"]
rpcv = d.get("rpcVersion", 1)

secret = hashlib.sha256((OBS_PASSWORD + salt).encode()).digest()
secret_b64 = base64.b64encode(secret).decode()
auth = base64.b64encode(hashlib.sha256((secret_b64 + challenge).encode()).digest()).decode()

ws.send(json.dumps({"op": 1, "d": {"rpcVersion": rpcv, "authentication": auth}}))
raw = ws.recv()
print("Identified:", json.loads(raw).get("op"))

# Test GetSceneList
req = {"op": 6, "d": {"requestType": "GetSceneList", "requestId": "1"}}
ws.send(json.dumps(req))
raw2 = ws.recv()
print("GetSceneList:", json.dumps(json.loads(raw2), indent=2)[:500])

ws.close()
