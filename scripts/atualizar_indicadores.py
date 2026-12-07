#!/usr/bin/env python3
"""Consulta indicadores oficiais, preservando o último valor válido por série."""
import datetime as dt
import json
from pathlib import Path
from urllib.request import Request, urlopen

DEST = Path("data/indicadores-auto.json")
try:
    state = json.loads(DEST.read_text(encoding="utf-8"))
except (FileNotFoundError, ValueError):
    state = {"indicadores": {}}
state.setdefault("indicadores", {})
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
def get(url):
    req = Request(url, headers={"User-Agent": "EconomiaSemMisterio/1.0", "Accept": "application/json"})
    with urlopen(req, timeout=25) as response:
        return json.load(response)
series = {
    "selic": (432, "Selic meta", "% a.a.", "https://dadosabertos.bcb.gov.br/dataset/432-taxa-de-juros---meta-selic-definida-pelo-copom"),
    "cdi": (12, "CDI diário", "% a.d.", "https://dadosabertos.bcb.gov.br/dataset/12-taxa-de-juros---cdi"),
    "dolar": (10813, "Dólar comercial venda", "R$/US$", "https://dadosabertos.bcb.gov.br/dataset/10813-taxa-de-cambio---livre---dolar-americano-venda"),
}
for key, (code, label, unit, source) in series.items():
    try:
        url = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados/ultimos/30?formato=json"
        try:
            rows = get(url)
        except Exception:
            # Alternativa com datas explícitas, caso /ultimos seja recusado.
            start = (now - dt.timedelta(days=45)).strftime("%d/%m/%Y")
            end = now.strftime("%d/%m/%Y")
            from urllib.parse import urlencode
            base = f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{code}/dados"
            rows = get(base + "?" + urlencode({"formato": "json", "dataInicial": start, "dataFinal": end}))
        if not rows: raise ValueError("série vazia")
        valid = [x for x in rows if x.get("valor") not in ("", None)]
        row = valid[-1]
        history = [{"data": x["data"], "valor": float(x["valor"].replace(",", "."))} for x in valid]
        state["indicadores"][key] = {"nome": label, "valor": history[-1]["valor"], "unidade": unit,
            "referencia": row["data"], "fonte": "Banco Central do Brasil", "url_fonte": source, "historico": history}
        print("OK", key, row["data"])
    except Exception as exc:
        print("Falha", key, str(exc), "- valor anterior mantido se existir")
try:
    rows = get("https://apisidra.ibge.gov.br/values/t/1737/n1/all/v/63/p/last%2012")
    valid = [{"data": x["D3C"], "valor": float(x["V"].replace(",", "."))} for x in rows[1:]
             if x.get("V") not in ("-", "...", "..", "X", "", None)]
    if not valid: raise ValueError("IPCA vazio")
    last = valid[-1]
    state["indicadores"]["ipca"] = {"nome": "IPCA mensal", "valor": last["valor"], "unidade": "%",
        "referencia": last["data"][4:6] + "/" + last["data"][:4],
        "fonte": "IBGE / SIDRA", "url_fonte": "https://sidra.ibge.gov.br/tabela/1737",
        "historico": valid}
    print("OK ipca", last["data"])
except Exception as exc:
    print("Falha ipca", str(exc), "- valor anterior mantido se existir")
if not state["indicadores"]:
    raise SystemExit("Nenhuma fonte respondeu e não há valores anteriores")
state["consultado_em"] = now.isoformat(timespec="minutes")
DEST.parent.mkdir(parents=True, exist_ok=True)
DEST.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
