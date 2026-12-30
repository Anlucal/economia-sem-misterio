#!/usr/bin/env python3
"""Atualiza cotações de mercado sem fabricar valores; mantém último dado válido."""
import csv
import datetime as dt
import io
import json
from pathlib import Path
from zoneinfo import ZoneInfo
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
def market_date(value):
    """Return a comparable calendar date for either data source format."""
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(value, pattern).date()
        except (TypeError, ValueError):
            pass
    return None

COMMODITIES = {"ouro": "GC=F", "brent": "BZ=F"}
DAILY_MARKETS = ("ibovespa", "sp500", *COMMODITIES)

def daily_history(key, points, collected_day):
    # The latest daily candle may still be intraday. Only previous calendar
    # days from a successful daily-source fetch enter the daily chart.
    # This intentionally does not promise the same-day close even after hours.
    if key not in DAILY_MARKETS:
        return points, None
    day = market_date(points[-1]["data"])
    if day is None or day >= collected_day:
        return [p for p in points if (market_date(p["data"]) or collected_day) < collected_day], "provisoria"
    return points, "historica"

def save(key, points, unit, source, decimals=2, symbol=None):
    points = [p for p in points if p.get("valor") is not None]
    if not points:
        raise ValueError("sem cotações válidas")
    last = points[-1]
    prev = points[-2]["valor"] if len(points)>1 else None
    change = round((last["valor"]/prev-1)*100, 2) if prev not in (None, 0) else None
    # The commodity futures trade overnight. Use the exchange's civil date
    # (New York, as reported by the Yahoo contract series), not B3 hours.
    # Only a fresh retrieval of a prior trading date may enter history.
    cutoff = min(now.date(), now.astimezone(ZoneInfo("America/New_York")).date()) if key in COMMODITIES else now.date()
    history, quote_type = daily_history(key, points, cutoff)
    state["mercados"][key] = {"valor": last["valor"], "unidade": unit,
        "referencia": last["data"], "variacao": change, "decimais": decimals,
        "historico": history[-30:], "fonte_interna": source, "coletado_em": now.isoformat(timespec="minutes")}
    if symbol:
        state["mercados"][key]["instrumento"] = symbol
    if quote_type:
        state["mercados"][key]["tipo_cotacao"] = quote_type
    print("OK", key, last["data"], last["valor"])

def yahoo(symbol):
    url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(symbol, safe="") + "?range=2mo&interval=1d"
    data = json.loads(read(url))["chart"]["result"][0]
    tz = dt.timezone.utc
    if symbol in COMMODITIES.values():
        meta = data["meta"]
        if meta.get("symbol") != symbol or meta.get("instrumentType") != "FUTURE" or meta.get("exchangeTimezoneName") != "America/New_York":
            raise ValueError("instrumento futuro ou fuso da fonte não confirmado")
        tz = ZoneInfo(meta["exchangeTimezoneName"])
    timestamps = data["timestamp"]
    closes = data["indicators"]["quote"][0]["close"]
    return [{"data":dt.datetime.fromtimestamp(t,tz).strftime("%d/%m/%Y"),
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
            if key in COMMODITIES:
                # Spot gold / Brent from an unidentified series is not a substitute
                # for GC=F / BZ=F futures. Retain the last verified instrument.
                raise
            fallback={"ibovespa":"^bvsp","sp500":"^spx"}
            points=stooq(fallback[key])
            source = "Stooq"
        else:
            source = "Yahoo Finance"
        save(key,points,unit,source,symbol=symbol if key in COMMODITIES else None)
    except Exception as exc:
        print("Falha",key,str(exc),"- dado anterior preservado")
        if key in state["mercados"]:
            old = state["mercados"][key]
            old["status"] = "desatualizado"
            if key in COMMODITIES and old.get("instrumento") != COMMODITIES[key]:
                # Legacy data may mix spot and future series. Unknown provenance
                # must not be presented as a verified futures quotation.
                old["tipo_cotacao"] = "provisoria"
                old["historico"] = []
            elif key in DAILY_MARKETS and not old.get("tipo_cotacao"):
                # Legacy cached rows have no verified close provenance.
                old_day = market_date(old.get("referencia"))
                if old_day is not None:
                    old["historico"] = [x for x in old.get("historico", []) if market_date(x.get("data")) != old_day]
                old["tipo_cotacao"] = "provisoria"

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
