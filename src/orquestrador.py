import json
import os
import sqlite3
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

DB_PATH = Path(__file__).resolve().parent.parent / "flow.db"


def _init_db():
    con = sqlite3.connect(str(DB_PATH))
    con.execute("""
        CREATE TABLE IF NOT EXISTS persona (
            id TEXT PRIMARY KEY,
            url_foto TEXT NOT NULL,
            email TEXT DEFAULT '',
            perfil_id TEXT DEFAULT '',
            driver TEXT DEFAULT '',
            status TEXT NOT NULL DEFAULT 'pendente'
        )
    """)
    con.execute("""
        CREATE TABLE IF NOT EXISTS take (
            id TEXT PRIMARY KEY,
            persona_id TEXT NOT NULL,
            score REAL DEFAULT 0,
            path TEXT DEFAULT '',
            escolhido INTEGER DEFAULT 0,
            FOREIGN KEY (persona_id) REFERENCES persona(id)
        )
    """)
    con.commit()
    return con


def _executar_l0(con, persona_id: str, url_foto: str) -> str:
    from persona_fonte import processar
    return processar(url_foto, persona_id)


def _executar_l1(caminho_jpg: str) -> str:
    from flow_bridge import enviar
    return enviar(caminho_jpg)


def _executar_l2(media_id: str, persona_id: str) -> dict:
    from take_gen import gerar_takes
    return gerar_takes(media_id, persona_id)


def _executar_l3(persona_id: str, takes: dict) -> list:
    from curadoria import curar
    return curar(persona_id, takes)


def _executar_l4(caminho_mp4: str):
    from obs_driver import OBSDriver
    with OBSDriver() as obs:
        obs.start(caminho_mp4)
        time.sleep(3)


def _executar_l5(persona_id: str) -> dict:
    from verify_bridge import verificar
    return verificar(persona_id)


def _salvar_takes(con, persona_id: str, takes: dict, scores: list):
    for key, path in takes.items():
        score = 0.0
        for s in scores:
            if s.get("path") == path:
                score = s.get("score", 0)
                break
        con.execute(
            "INSERT OR REPLACE INTO take (id, persona_id, score, path, escolhido) VALUES (?, ?, ?, ?, ?)",
            (f"{persona_id}_{key}", persona_id, score, path, 0),
        )
    con.commit()


def rodar_pipeline(url_foto: str, persona_id: str) -> dict:
    con = _init_db()
    con.execute(
        "INSERT OR REPLACE INTO persona (id, url_foto, status) VALUES (?, ?, 'processando')",
        (persona_id, url_foto),
    )
    con.commit()

    try:
        print("=== L0: persona_fonte ===", flush=True)
        caminho_jpg = _executar_l0(con, persona_id, url_foto)
        con.execute("UPDATE persona SET status='l0_ok' WHERE id=?", (persona_id,))
        con.commit()

        print("=== L1: flow_bridge ===", flush=True)
        media_id = _executar_l1(caminho_jpg)
        con.execute("UPDATE persona SET status='l1_ok' WHERE id=?", (persona_id,))
        con.commit()

        print("=== L2: take_gen ===", flush=True)
        takes = _executar_l2(media_id, persona_id)
        con.execute("UPDATE persona SET status='l2_ok' WHERE id=?", (persona_id,))
        con.commit()

        print("=== L3: curadoria ===", flush=True)
        curados = _executar_l3(persona_id, takes)
        con.execute("UPDATE persona SET status='l3_ok' WHERE id=?", (persona_id,))
        con.commit()

        primeiro_curado = curados[0] if curados else None
        segundo_curado = curados[1] if len(curados) > 1 else None

        tentativa = 0
        aprovado = False
        while tentativa < 2 and not aprovado:
            caminho_usar = primeiro_curado if tentativa == 0 else segundo_curado
            if not caminho_usar:
                print(f"  [L6] Sem take para tentativa {tentativa+1}", flush=True)
                break

            print(f"=== L4: obs_driver (tentativa {tentativa+1}) ===", flush=True)
            _executar_l4(caminho_usar)
            con.execute("UPDATE persona SET status='l4_ok' WHERE id=?", (persona_id,))
            con.commit()

            print(f"=== L5: verify_bridge (tentativa {tentativa+1}) ===", flush=True)
            try:
                resultado = _executar_l5(persona_id)
            except Exception as e:
                print(f"  [L5] Erro: {e}", flush=True)
                resultado = {"aprovado": False, "erro": str(e)}

            if resultado.get("aprovado"):
                aprovado = True
                con.execute(
                    "UPDATE persona SET status='verificado' WHERE id=?",
                    (persona_id,),
                )
                print("  [L6] Persona VERIFICADA!", flush=True)
            else:
                tentativa += 1
                if tentativa < 2:
                    con.execute(
                        "UPDATE persona SET status='reprovado_tentativa_1' WHERE id=?",
                        (persona_id,),
                    )
                    print(f"  [L6] Reprovado, tentativa {tentativa+1}/2", flush=True)

        if not aprovado:
            con.execute(
                "UPDATE persona SET status='falha' WHERE id=?",
                (persona_id,),
            )
            print("  [L6] Persona FALHOU apos 2 tentativas", flush=True)

        con.commit()
        return {"persona_id": persona_id, "status": "verificado" if aprovado else "falha"}

    except Exception as e:
        con.execute(
            "UPDATE persona SET status='erro' WHERE id=?",
            (persona_id,),
        )
        con.commit()
        return {"persona_id": persona_id, "status": "erro", "erro": str(e)}


def processar_lote(personas: list) -> list:
    resultados = []
    for url_foto, persona_id in personas:
        print(f"\n{'='*60}", flush=True)
        print(f"Processando {persona_id}...", flush=True)
        try:
            res = rodar_pipeline(url_foto, persona_id)
        except Exception as e:
            res = {"persona_id": persona_id, "status": "erro", "erro": str(e)}
        resultados.append(res)
        print(f"Resultado {persona_id}: {res['status']}", flush=True)
    return resultados


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--persona", required=True, help="URL da foto")
    parser.add_argument("--id", default="teste", help="ID da persona")
    args = parser.parse_args()
    res = rodar_pipeline(args.persona, args.id)
    print(json.dumps(res, indent=2))
