"""
============================================================================
 PEL 220 - Internet das Coisas e Gêmeos Digitais | Gêmeo digital da estufa
 Centro Universitário FEI - Prof. Rafael Gomes Alves
----------------------------------------------------------------------------
 API DE HISTÓRICO: o passado da estufa em JSON, para o gêmeo digital.

 O Grafana da Aula 8 lia o MySQL do Cygnus com SQL. O gêmeo (Godot) não fala
 SQL: este serviço faz as mesmas consultas e devolve séries prontas para
 desenhar. O caminho do dado continua o mesmo:

   dispositivo -> MQTT -> IoT Agent -> Orion -> Cygnus -> MySQL -> ESTA API -> gêmeo

   GET /v1/saude                       o banco responde? quantas tabelas?
   GET /v1/series?minutos=60&pontos=240[&tipos=AirSensor,Fan]
       todas as séries do caminho /pel220 (uma tabela por entidade), reduzidas
       a no máximo `pontos` pontos por série:
         números -> média em cada janela
         textos  -> só as mudanças (ON/OFF), boas para uma linha do tempo

 Resposta de /v1/series:
   {"agora": 1764170000.0, "de": ..., "ate": ...,
    "series": {"urn:ngsi-ld:AirSensor:001": {"tipo": "AirSensor",
                 "temperature": [[1764169000.0, 27.4], ...], "humidity": [...]}, ...}}
 Os instantes são segundos desde 1970 (UTC), como o TimeInstant do Orion.

 Variáveis de ambiente (padrão entre parênteses):
   MYSQL_HOST (mysql-db)  MYSQL_PORT (3306)  MYSQL_USER (root)  MYSQL_PASS (123)
   BANCO (fei)  CAMINHO (/pel220)  PORTA (8090)
============================================================================
"""
from __future__ import annotations

import os
import time

import pymysql
from fastapi import FastAPI, HTTPException, Query

MYSQL = dict(host=os.getenv("MYSQL_HOST", "mysql-db"), port=int(os.getenv("MYSQL_PORT", "3306")),
             user=os.getenv("MYSQL_USER", "root"), password=os.environ["MYSQL_PASS"])
BANCO = os.getenv("BANCO", "fei")
CAMINHO = os.getenv("CAMINHO", "/pel220")
PORTA = int(os.getenv("PORTA", "8090"))

# O Cygnus põe o caminho na frente do nome da tabela: /pel220 -> pel220_...
PREFIXO = CAMINHO.strip("/").replace("/", "_") + "_"

app = FastAPI(title="PEL 220 - Histórico da estufa")


def conectar():
    return pymysql.connect(**MYSQL, database=BANCO, connect_timeout=3, read_timeout=10,
                           cursorclass=pymysql.cursors.Cursor)


def tabelas(cur) -> list[str]:
    cur.execute("SHOW TABLES")
    return [linha[0] for linha in cur.fetchall() if linha[0].startswith(PREFIXO)]


def numero(texto: str):
    try:
        return float(texto)
    except (TypeError, ValueError):
        return None


def reduzir(pontos: list[tuple[float, str]], de: float, ate: float, maximo: int) -> list[list]:
    """Números: média por janela. Textos: só as mudanças (e o último valor)."""
    if not pontos:
        return []
    valores = [numero(v) for _, v in pontos]
    if all(v is not None for v in valores):
        largura = max(1e-6, (ate - de) / maximo)
        janelas: dict[int, list[float]] = {}
        instantes: dict[int, list[float]] = {}
        for (t, _), v in zip(pontos, valores):
            k = int((t - de) // largura)
            janelas.setdefault(k, []).append(v)
            instantes.setdefault(k, []).append(t)
        return [[round(sum(instantes[k]) / len(instantes[k]), 3),
                 round(sum(janelas[k]) / len(janelas[k]), 4)] for k in sorted(janelas)]
    saida, anterior = [], None
    for t, v in pontos:
        if v != anterior:
            saida.append([round(t, 3), v])
            anterior = v
    if saida[-1][0] != round(pontos[-1][0], 3):
        saida.append([round(pontos[-1][0], 3), pontos[-1][1]])   # até onde o estado vale
    return saida


@app.get("/v1/saude")
def saude() -> dict:
    try:
        with conectar() as con, con.cursor() as cur:
            n = len(tabelas(cur))
    except pymysql.MySQLError as erro:
        raise HTTPException(503, f"MySQL indisponível: {erro}") from erro
    return {"mysql": "ok", "banco": BANCO, "caminho": CAMINHO, "tabelas": n}


@app.get("/v1/series")
def series(minutos: float = Query(60, gt=0, le=1440), pontos: int = Query(240, ge=10, le=2000),
           tipos: str = "") -> dict:
    ate = time.time()
    de = ate - minutos * 60.0
    filtro = {t.strip() for t in tipos.split(",") if t.strip()}
    saida: dict[str, dict] = {}
    try:
        with conectar() as con, con.cursor() as cur:
            for tabela in tabelas(cur):
                tipo = tabela.rsplit("_", 1)[-1]          # ..._SoilSensor_002_SoilSensor -> SoilSensor
                if filtro and tipo not in filtro:
                    continue
                cur.execute(f"SELECT recvTimeTs, entityId, entityType, attrName, attrValue FROM `{tabela}` "
                            "WHERE recvTimeTs >= %s ORDER BY recvTimeTs", (int(de * 1000),))
                brutos: dict[tuple[str, str], list[tuple[float, str]]] = {}
                tipos_ent: dict[str, str] = {}
                for ts, ent, tp, nome, valor in cur.fetchall():
                    brutos.setdefault((ent, nome), []).append((int(ts) / 1000.0, valor))
                    tipos_ent[ent] = tp
                for (ent, nome), lista in brutos.items():
                    serie = saida.setdefault(ent, {"tipo": tipos_ent[ent]})
                    serie[nome] = reduzir(lista, de, ate, pontos)
    except pymysql.MySQLError as erro:
        raise HTTPException(503, f"MySQL indisponível: {erro}") from erro
    return {"agora": ate, "de": de, "ate": ate, "series": saida}


if __name__ == "__main__":
    import uvicorn
    print(f"Histórico em http://localhost:{PORTA}/v1/series (banco {BANCO}, tabelas {PREFIXO}*)", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=PORTA, log_level="warning")
