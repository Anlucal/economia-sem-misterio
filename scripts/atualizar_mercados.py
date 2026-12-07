#!/usr/bin/env python3
"""Atualiza cotações de mercado sem fabricar valores; mantém último dado válido."""
import csv
import datetime as dt
import io
import json
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

DEST = Path("data/mercados-auto.json")
try:
    state = json.loads(DEST.read_text(encoding="utf-8"))
except (FileNotFoundError, ValueError):
    state = {"mercados": {}}
state.setdefault("mercados", {})
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=-3)))
def read(url, accept="application/json"):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; EconomiaSemMisterio/1.0)", "Accept": accept})
    with urlopen(req, timeout=22) as r:
        return r.read().decode("utf-8")
def save(key, points, unit, source, decimals=2):
    points = [p for p in points if p.get("valor") is not None]
    if not points:
        raise ValueError("sem cotações válidas")
    last = points[-1]
    prev = points[-2]["valor"] if len(points)>1 else None
    change = round((last["valor"]/prev-1)*100, 2) if prev not in (None, 0) else None
    state["mercados"][key] = {"valor": last["valor"], "unidade": unit,
        "referencia": last["data"], "variacao": change, "decimais": decimals,
        "historico": points[-30:], "fonte_interna": source}
    print("OK", key, last["data"], last["valor"])

def yahoo(symbol):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(symbol, safe="") + "?range=2mo&interval=1d"
    data = json.loads(read(url))["chart"]["result"][0]
    timestamps = data["timestamp"]
    closes = data["indicators"]["quote"][0]["close"]
    return [{"data":dt.datetime.fromtimestamp(t,dt.timezone.utc).strftime("%d/%m/%Y"),
             "valor":round(float(v),5)} for t,v in zip(timestamps,closes) if v is not None]

def stooq(symbol):
    raw=read("https://stooq.com/q/d/l/?s="+quote(symbol)+"&i=d&d1="+(now-dt.timedelta(days=65)).strftime("%Y%m%d")+"&d2="+now.strftime("%Y%m%d"),"text/csv")
    return [{"data":r["Date"],"valor":float(r["Close"])} for r in csv.DictReader(io.StringIO(raw)) if r.get("Close") not in (None,"","N/D")]

for key,symbol,unit in [
    ("ibovespa","^BVSP","pontos"),
    ("sp500","^GSPC","pontos"),
    ("ouro","GC=F","US$"),
    ("brent","BZ=F","US$"),
]:
    try:
        try:
            points=yahoo(symbol)
        except Exception as exc:
            print("Yahoo indisponível", key, str(exc))
            fallback={"ibovespa":"^bvsp","sp500":"^spx","ouro":"xauusd","brent":"brent"}
            points=stooq(fallback[key])
        save(key,points,unit,"Yahoo Finance / Stooq")
    except Exception as exc:
        print("Falha",key,str(exc),"- dado anterior preservado")

try:
    data=json.loads(read("https://api.coingecko.com/api/v3/coins/bitcoin/market_chart?vs_currency=usd&days=30&interval=daily"))
    points=[]
    for ms,v in data["prices"]:
        date=dt.datetime.fromtimestamp(ms/1000,dt.timezone.utc).strftime("%d/%m/%Y")
        if points and points[-1]["data"]==date:
            points[-1]["valor"]=round(float(v),2)
        else:
            points.append({"data":date,"valor":round(float(v),2)})
    save("bitcoin",points,"US$","CoinGecko")
except Exception as exc:
    print("Falha bitcoin",str(exc),"- dado anterior preservado")

try:
    raw=read("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS10","text/csv")
    points=[]
    for row in csv.DictReader(io.StringIO(raw)):
        v=row.get("DGS10")
        if v and v not in (".",""):
            points.append({"data":row["observation_date"],"valor":float(v)})
    save("treasury10",points[-30:],"% a.a.","FRED / US Treasury",3)
except Exception as exc:
    print("FRED indisponível",str(exc),"- tentando rendimento US10Y")
    try:
        save("treasury10", yahoo("^TNX"), "% a.a.", "Yahoo Finance / US10Y", 3)
    except Exception as second:
        print("Falha treasury10",str(second),"- dado anterior preservado")

state["consultado_em"]=now.isoformat(timespec="minutes")
DEST.parent.mkdir(parents=True,exist_ok=True)
DEST.write_text(json.dumps(state,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
