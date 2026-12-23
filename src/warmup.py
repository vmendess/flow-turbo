import os
import random
import sqlite3
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

DB_PATH = Path(__file__).resolve().parent.parent / "flow.db"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gate import pode_aquecer
from persona_browser import start as browser_start, stop as browser_stop


def _obter_personas_para_aquecer() -> list:
    con = sqlite3.connect(str(DB_PATH))
    rows = con.execute(
        "SELECT id FROM persona WHERE status = 'verificado'"
    ).fetchall()
    con.close()
    return [{"id": r[0]} for r in rows]


def _acao_aleatoria(page) -> str:
    acoes = ["scroll", "like", "pause", "post", "dm"]
    acao = random.choice(acoes)

    if acao == "scroll":
        page.evaluate("window.scrollBy(0, Math.random() * 500 + 100)")
        time.sleep(random.uniform(2, 5))

    elif acao == "like":
        try:
            like = page.query_selector("div[aria-label='Like']")
            if like:
                like.click()
                time.sleep(random.uniform(1, 3))
        except Exception:
            pass

    elif acao == "pause":
        time.sleep(random.uniform(5, 15))

    elif acao == "post":
        try:
            page.goto("https://www.facebook.com/", timeout=30000)
            time.sleep(3)
            try:
                criar = page.query_selector("div[aria-label='Create a post']")
                if criar:
                    criar.click()
                    time.sleep(2)
                    page.keyboard.press("Escape")
            except Exception:
                pass
        except Exception:
            pass

    elif acao == "dm":
        try:
            page.goto("https://www.facebook.com/messages", timeout=30000)
            time.sleep(3)
        except Exception:
            pass

    return acao


def aquecer(persona_id: str):
    if not pode_aquecer(persona_id):
        print(f"  [L9] {persona_id} não pode aquecer (não verificado)", flush=True)
        return

    info = browser_start(persona_id)
    ws_url = info["ws_endpoint"]

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(ws_url)
        context = browser.new_context()
        page = context.new_page()

        try:
            page.goto("https://www.facebook.com/", timeout=60000)
            time.sleep(5)
            acao = _acao_aleatoria(page)
            print(f"  [L9] {persona_id}: {acao}", flush=True)
        finally:
            try:
                page.close()
            except Exception:
                pass
            browser.close()
            browser_stop(persona_id)


def ciclo():
    personas = _obter_personas_para_aquecer()
    if not personas:
        print("  [L9] Nenhuma persona verificada para aquecer", flush=True)
        return

    for p in personas:
        if pode_aquecer(p["id"]):
            aquecer(p["id"])
            intervalo = random.uniform(60, 300)
            print(f"  [L9] Aguardando {intervalo:.0f}s...", flush=True)
            time.sleep(intervalo)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--ciclo":
        ciclo()
    else:
        print("Uso: python src/warmup.py --ciclo")
