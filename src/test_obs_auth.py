import json, websocket, base64, hashlib, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dotenv import load_dotenv
load_dotenv()

OBS_PASSWORD = os.environ.get("OBS_WS_PASSWORD", "")
print("Using password:", repr(OBS_PASSWORD))

ws = websocket.create_connection("ws://127.0.0.1:4455", timeout=5)
hello = json.loads(ws.recv())
d = hello["d"]
challenge = d["authentication"]["challenge"]
salt = d["authentication"]["salt"]
rpcv = d.get("rpcVersion", 1)

secret = hashlib.sha256((OBS_PASSWORD + salt).encode()).digest()
secret_b64 = base64.b64encode(secret).decode()
auth = base64.b64encode(hashlib.sha256((secret_b64 + challenge).encode()).digest()).decode()
print("auth:", auth)

identify = {"op": 1, "d": {"rpcVersion": rpcv, "authentication": auth}}
ws.send(json.dumps(identify))
ws.settimeout(5)
try:
    raw = ws.recv()
    resp = json.loads(raw)
    print("Response op:", resp.get("op"))
    if resp.get("op") == 2:
        print("*** AUTH OK ***")
        # Test a simple request
        req = {"op": 6, "d": {"requestType": "GetVersion", "requestId": "1"}}
        ws.send(json.dumps(req))
        raw2 = ws.recv()
        resp2 = json.loads(raw2)
        print("Version response:", json.dumps(resp2, indent=2)[:300])
except Exception as e:
    print("Failed:", e)
    print("Connected:", ws.connected)
ws.close()
