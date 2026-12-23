import json
import os
import random
import re
import sqlite3
import string
import sys
import time
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

sys.path.insert(0, str(Path(__file__).resolve().parent))
from persona_browser import start_pw, stop_pw
from orquestrador import _init_db

SMS_BASE = os.environ.get("SMS_BASE", "https://api.sms-man.com/control")
SMS_TOKEN = os.environ.get("SMS_TOKEN", "")
SMS_COUNTRY_ID = os.environ.get("SMS_COUNTRY_ID", "150")
SMS_APPLICATION_ID = os.environ.get("SMS_APPLICATION_ID", "124")
CATCHALL_DOMINIO = os.environ.get("CATCHALL_DOMINIO", "toquedefe.app")
FB_SENHA = os.environ.get("FB_SENHA_PADRAO", "")
DB_PATH = Path(__file__).resolve().parent.parent / "flow.db"

NOMES_MASC = [
    "Joao", "Pedro", "Lucas", "Gabriel", "Rafael", "Matheus", "Felipe", "Gustavo",
    "Diego", "Bruno", "Carlos", "Paulo", "Eduardo", "Vitor", "Rodrigo", "Andre",
    "Marcos", "Thiago", "Leonardo", "Ricardo",
]
NOMES_FEM = [
    "Ana", "Maria", "Juliana", "Camila", "Fernanda", "Larissa", "Amanda", "Patricia",
    "Bruna", "Marcela", "Carla", "Tatiane", "Vanessa", "Aline", "Jessica", "Leticia",
    "Luciana", "Renata", "Simone", "Daniela",
]
SOBRENOMES = [
    "Silva", "Santos", "Oliveira", "Souza", "Lima", "Pereira", "Costa", "Almeida",
    "Nascimento", "Rodrigues", "Martins", "Barbosa", "Araujo", "Ribeiro", "Carvalho",
    "Gomes", "Alves", "Melo", "Monteiro", "Teixeira",
]


def _slug() -> str:
    return "".join(random.choices(string.ascii_lowercase + string.digits, k=12))


def _email() -> str:
    return f"{_slug()}@{CATCHALL_DOMINIO}"


def _nome_brasileiro() -> tuple:
    masc = random.choice([True, False])
    nome = random.choice(NOMES_MASC if masc else NOMES_FEM)
    sobrenome = random.choice(SOBRENOMES)
    sexo = "2" if masc else "1"
    inicio = date(1990, 1, 1)
    fim = date(2002, 12, 31)
    delta = fim - inicio
    aniversario = inicio + timedelta(days=random.randint(0, delta.days))
    return nome, sobrenome, sexo, aniversario.day, aniversario.month, aniversario.year


def _sms_pedir_numero() -> dict:
    url = f"{SMS_BASE}/get-number?token={SMS_TOKEN}&country_id={SMS_COUNTRY_ID}&application_id={SMS_APPLICATION_ID}"
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.loads(r.read())
    if resp.get("code") == 1 or resp.get("status") == "ok":
        pass
    elif resp.get("request_id") and resp.get("number"):
        pass
    else:
        raise RuntimeError(f"Falha pedir numero SMS: {resp}")
    request_id = str(resp.get("request_id") or resp.get("requestId") or "")
    numero = str(resp.get("number") or "")
    if not request_id or not numero:
        raise RuntimeError(f"Sem request_id/number: {resp}")
    print(f"  [L8] SMS numero: {numero} (request_id={request_id})", flush=True)
    return {"request_id": request_id, "number": numero}


def _sms_aguardar_codigo(request_id: str, timeout_s: int = 180) -> str:
    t0 = time.time()
    while time.time() - t0 < timeout_s:
        url = f"{SMS_BASE}/get-sms?token={SMS_TOKEN}&request_id={request_id}"
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=30) as r:
            resp = json.loads(r.read())
        if resp.get("status") == "ok" and resp.get("sms_code"):
            codigo = str(resp["sms_code"]).strip()
            print(f"  [L8] Codigo SMS recebido: {codigo}", flush=True)
            return codigo
        time.sleep(5)
    raise RuntimeError(f"SMS_TIMEOUT_{timeout_s}s")


def _sms_set_status(request_id: str, status: str = "ready"):
    url = f"{SMS_BASE}/set-status?token={SMS_TOKEN}&request_id={request_id}&status={status}"
    try:
        urllib.request.urlopen(url, timeout=10)
    except Exception:
        pass


def _cadastrar_facebook_pw(page, email: str, senha: str) -> bool:
    nome, sobrenome, sexo, dia, mes, ano = _nome_brasileiro()
    print(f"  [L8] Nome: {nome} {sobrenome} | Sexo: {sexo} | Nasc: {dia}/{mes}/{ano}", flush=True)

    page.goto("https://www.facebook.com/r.php?locale=en_US", timeout=60000)
    page.wait_for_timeout(5000)

    inputs = page.locator("input:visible")
    if inputs.count() >= 4:
        inputs.nth(0).fill(nome)
        inputs.nth(1).fill(sobrenome)
        inputs.nth(2).fill(email)
        inputs.nth(3).fill(senha)
    page.wait_for_timeout(3000)

    MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    page.locator("[aria-label='Select Month']").first.click()
    page.wait_for_timeout(500)
    page.get_by_role("option", name=MONTHS[int(mes) - 1]).first.click()
    page.wait_for_timeout(500)

    page.locator("[aria-label='Select Day']").first.click()
    page.wait_for_timeout(500)
    page.get_by_role("option", name=str(dia)).first.click()
    page.wait_for_timeout(500)

    page.locator("[aria-label='Select Year']").first.click()
    page.wait_for_timeout(500)
    page.get_by_role("option", name=str(ano)).first.click()
    page.wait_for_timeout(500)

    gender_val = "Female" if sexo == "1" else "Male"
    page.locator("[aria-label='Gender']").first.click()
    page.wait_for_timeout(500)
    options = page.locator("[role='option']:visible")
    for i in range(options.count()):
        if options.nth(i).inner_text() == gender_val:
            options.nth(i).click()
            break
    page.wait_for_timeout(500)

    page.locator("[role='button']:has-text('Submit')").first.click()

    # Wait for the next screen (tel input, checkpoint, or error)
    for _ in range(40):
        page.wait_for_timeout(500)
        body = page.inner_text("body") or ""
        for keyword in ["incorreto", "invalido", "ja esta em uso", "erro"]:
            if keyword in body.lower():
                raise RuntimeError("FACEBOOK_ERRO: " + body[:200])
        if page.locator("input[type='tel']").count():
            return True
        if "/checkpoint" in page.url or "sms" in page.url.lower() or "confirm" in page.url.lower():
            return True

    raise RuntimeError("FACEBOOK_SEM_TEL_APOS_20S url=" + page.url)


def _preencher_sms_pw(page, numero: str):
    page.wait_for_timeout(5000)
    tel = page.locator("input[type='tel']")
    tel.first.wait_for(timeout=30000)
    tel.first.fill(numero)
    page.locator("button:has-text('Next')").click()


def _preencher_codigo_sms_pw(page, codigo: str):
    inputs = page.locator("input[type='tel']")
    count = inputs.count()
    if count >= len(codigo):
        for i, c in enumerate(codigo):
            inputs.nth(i).fill(c)
    else:
        page.locator("input[type='tel']").first.fill(codigo)
    page.locator("button:has-text('Next')").click()
    page.wait_for_timeout(5000)


def _esta_na_tela_selfie_pw(page) -> bool:
    if "/checkpoint" in page.url:
        return True
    texto = page.inner_text("body") or ""
    if re.search(r"(selfie|camera|upload.*photo|verify.*identity)", texto, re.IGNORECASE):
        return True
    return False


def _salvar_no_db(persona_id: str, url_foto: str, email: str, status: str, driver: str = "", perfil_id: str = ""):
    con = sqlite3.connect(str(DB_PATH))
    con.execute(
        "INSERT OR REPLACE INTO persona (id, url_foto, email, perfil_id, driver, status) VALUES (?, ?, ?, ?, ?, ?)",
        (persona_id, url_foto, email, perfil_id or persona_id, driver, status),
    )
    con.commit()
    con.close()


def _chamar_l6(url_foto: str, persona_id: str):
    from orquestrador import rodar_pipeline
    return rodar_pipeline(url_foto, persona_id)


def criar_conta(url_foto: str, persona_id: str, driver: str = "chrome_local", perfil_id: str = "", fora_do_teto: bool = False) -> dict:
    t0 = time.time()
    email = _email()
    senha = FB_SENHA
    print(f"  [L8] Email: {email}", flush=True)

    _init_db()

    if not fora_do_teto:
        con = sqlite3.connect(str(DB_PATH))
        ativas = con.execute(
            "SELECT COUNT(*) FROM persona WHERE status NOT IN ('falha','erro_cadastro')"
        ).fetchone()[0]
        con.close()
        if ativas >= 3:
            raise RuntimeError(f"IP_LOTADO: {ativas} ativas, maximo 3")

    page = start_pw(persona_id, fresh=True)

    try:
        _cadastrar_facebook_pw(page, email, senha)

        numero_info = _sms_pedir_numero()
        numero = numero_info["number"]
        request_id = numero_info["request_id"]

        _preencher_sms_pw(page, numero)
        page.wait_for_timeout(3000)

        codigo = _sms_aguardar_codigo(request_id)
        _preencher_codigo_sms_pw(page, codigo)

        page.wait_for_timeout(8000)

        if _esta_na_tela_selfie_pw(page):
            print("  [L8] Tela de selfie detectada", flush=True)
            _salvar_no_db(persona_id, url_foto, email, "pendente_verificacao", driver, perfil_id or persona_id)
            _sms_set_status(request_id, "ready")
            print("  [L8] Chamando L6...", flush=True)
            resultado = _chamar_l6(url_foto, persona_id)
            elapsed = time.time() - t0
            print(f"  [L8] Ciclo concluido em {elapsed:.0f}s", flush=True)
            return {
                "email": email,
                "perfil_id": perfil_id or persona_id,
                "driver": driver,
                "status": "pendente_verificacao",
                "l6": resultado,
                "tempo_s": round(elapsed),
            }
        else:
            print("  [L8] Cadastro concluido (sem selfie)", flush=True)
            _salvar_no_db(persona_id, url_foto, email, "pronto", driver, perfil_id or persona_id)
            _sms_set_status(request_id, "ready")
            elapsed = time.time() - t0
            return {
                "email": email,
                "perfil_id": perfil_id or persona_id,
                "driver": driver,
                "status": "pronto",
                "tempo_s": round(elapsed),
            }

    except Exception as e:
        _salvar_no_db(persona_id, url_foto, email, "erro_cadastro", driver, perfil_id or persona_id)
        try:
            _sms_set_status(request_id, "ready")
        except Exception:
            pass
        raise

    finally:
        stop_pw(persona_id)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--foto", required=True, help="URL da foto de perfil")
    parser.add_argument("--id", default=_slug(), help="ID da persona")
    parser.add_argument("--driver", default="chrome_local", help="chrome_local ou dolphin")
    parser.add_argument("--perfil-id", default="", help="ID do perfil (dolphin)")
    parser.add_argument("--fora-do-teto", action="store_true", help="Pular contagem de IP")
    args = parser.parse_args()
    res = criar_conta(args.foto, args.id, args.driver, args.perfil_id, args.fora_do_teto)
    print(json.dumps(res, indent=2))
