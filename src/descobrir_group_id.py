import json
import os
import urllib.request

BASE = os.environ.get("ADSPOWER_BASE", "http://local.adspower.net:50325")
API_KEY = os.environ.get("ADSPOWER_API_KEY", "")

HEADERS = {
    "Authorization": f"Bearer {API_KEY}",
    "Content-Type": "application/json",
}

ENV_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")


def _testar_group_id(gid: str) -> bool:
    body = json.dumps({
        "group_id": gid,
        "user_name": f"_probe_{gid}",
        "user_password": "Probe123!",
    }).encode()
    req = urllib.request.Request(
        f"{BASE}/api/v1/user/create",
        data=body, headers=HEADERS, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            resp = json.loads(r.read())
            if resp.get("code") == 0:
                uid = resp.get("data", {}).get("id", resp.get("data", {}).get("user_id", ""))
                if uid:
                    del_req = urllib.request.Request(
                        f"{BASE}/api/v1/user/delete",
                        data=json.dumps({"user_ids": [uid]}).encode(),
                        headers=HEADERS, method="POST",
                    )
                    try:
                        with urllib.request.urlopen(del_req, timeout=10):
                            pass
                    except Exception:
                        pass
                    return True
        return False
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return False
        raise


def descobrir():
    for gid in ("0", "1", "2"):
        if _testar_group_id(gid):
            return gid
    return None


def salvar_env(group_id: str):
    if not os.path.exists(ENV_PATH):
        return
    with open(ENV_PATH, "r", encoding="utf-8") as f:
        lines = f.readlines()
    novas = []
    found = False
    for line in lines:
        if line.strip().startswith("ADSPOWER_GROUP_ID="):
            novas.append(f"ADSPOWER_GROUP_ID={group_id}\n")
            found = True
        else:
            novas.append(line)
    if not found:
        novas.append(f"ADSPOWER_GROUP_ID={group_id}\n")
    with open(ENV_PATH, "w", encoding="utf-8") as f:
        f.writelines(novas)
    print(f"  ADSPOWER_GROUP_ID={group_id} salvo em .env", flush=True)


if __name__ == "__main__":
    gid = descobrir()
    if gid:
        salvar_env(gid)
    else:
        print("NENHUM_GROUP_ID_FUNCIONOU (assinatura paga necessária)", flush=True)
        salvar_env("0")
