#!/usr/bin/env python3
"""Atualização automática de manchetes públicas. Não gera análise com IA."""
import datetime as dt
import json
import pathlib
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

TZ = dt.timezone(dt.timedelta(hours=-3))
now = dt.datetime.now(TZ)
queries = [
    ("Brasil", "economia Brasil inflação Selic Copom mercado financeiro"),
    ("Mundo", "economia mundial Federal Reserve juros inflação mercados"),
]
entries = []
for area, query in queries:
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode({
        "q": query + " when:1d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"
    })
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "EconomiaSemMisterio/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            root = ET.fromstring(resp.read())
        for item in root.findall("./channel/item")[:5]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            source = item.find("source")
            if title and link.startswith("https://"):
                entries.append({"area": area, "titulo": title, "url": link,
                                "fonte": (source.text or "").strip() if source is not None else "",
                                "publicado": item.findtext("pubDate") or ""})
    except Exception as exc:
        print(f"Falha ao consultar {area}: {exc}")
if not entries:
    raise SystemExit("Sem notícias: preservando a última atualização válida.")
path = pathlib.Path("data/briefing-auto.json")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps({"atualizado_em": now.isoformat(timespec="minutes"),
    "tipo": "manchetes", "noticias": entries}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"Atualizadas {len(entries)} manchetes em {path}")
