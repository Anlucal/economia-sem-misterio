#!/usr/bin/env python3
"""Gera análise editorial somente quando OPENAI_API_KEY estiver configurada.
As entradas são manchetes RSS, não textos completos das matérias.
"""
import datetime as dt
import json
import os
from pathlib import Path
import urllib.request

source = Path("data/briefing-auto.json")
if not source.exists():
    print("Sem notícias coletadas; análise não alterada.")
    raise SystemExit(0)
key = os.environ.get("OPENAI_API_KEY", "").strip()
if not key:
    print("OPENAI_API_KEY ausente: mantendo análise anterior. Nenhuma chave deve ir para o site.")
    raise SystemExit(0)
news = json.loads(source.read_text(encoding="utf-8"))
items = news.get("noticias", [])
if not items:
    raise SystemExit("Sem manchetes para análise")
input_items = [{"area": n.get("area", ""), "titulo": n.get("titulo", ""),
                "fonte": n.get("fonte", ""), "url": n.get("url", ""),
                "publicado": n.get("publicado", "")} for n in items[:10]]
instructions = """Você é editor de economia de um portal brasileiro. Produza JSON estrito com campos
titulo, resumo_executivo, mundo, brasil, impacto_pessoal, pontos_atencao (array de até 4 strings).
Escreva em português claro, sem Markdown e sem recomendações financeiras individuais.
Você só recebeu títulos e metadados de notícias, NÃO os artigos integrais.
Não invente cotações, percentuais, resultados, datas de decisões ou fatos não contidos
explicitamente nos títulos. Trate toda previsão, expectativa, possibilidade ou opinião
como atribuição à fonte, nunca como decisão oficial ou fato consumado. Não extrapole
uma manchete para afirmar tendência de inflação, juros ou crescimento; não use palavras
como "disparada", "crise", "alta confirmada" sem dado verificável. Se fontes divergirem,
registre a divergência sem escolher uma versão. Não transforme previsão de juros do Fed
em decisão confirmada. Quando títulos não permitirem conclusões, diga que faltam dados.
Deixe explícito no resumo que a análise é baseada em manchetes, sem checagem independente.
Cada campo de texto tem no máximo 650 caracteres. Não inclua links nos textos."""
payload = {"model": os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"),
           "instructions": instructions,
           "input": json.dumps({"coletado_em": news.get("atualizado_em"),
                                  "manchetes": input_items}, ensure_ascii=False),
           "text": {"format": {"type": "json_schema", "name": "panorama",
             "strict": True, "schema": {"type": "object", "additionalProperties": False,
               "properties": {"titulo": {"type": "string"}, "resumo_executivo": {"type": "string"},
                 "mundo": {"type": "string"}, "brasil": {"type": "string"},
                 "impacto_pessoal": {"type": "string"},
                 "pontos_atencao": {"type": "array", "items": {"type": "string"}}},
               "required": ["titulo", "resumo_executivo", "mundo", "brasil",
                            "impacto_pessoal", "pontos_atencao"]}}}}
request = urllib.request.Request("https://api.openai.com/v1/responses",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    method="POST")
with urllib.request.urlopen(request, timeout=90) as response:
    result = json.load(response)
chunks = [p.get("text", "") for out in result.get("output", [])
          for p in out.get("content", []) if p.get("type") == "output_text"]
if not chunks:
    raise SystemExit("Modelo não retornou texto; preservando edição anterior.")
analysis = json.loads("".join(chunks))
for field in ["titulo", "resumo_executivo", "mundo", "brasil", "impacto_pessoal"]:
    if not isinstance(analysis.get(field), str) or not analysis[field].strip():
        raise SystemExit("Resposta incompleta: " + field)
analysis["atualizado_em"] = news["atualizado_em"]
analysis["base"] = "Somente títulos de notícias RSS; sem leitura integral ou checagem independente."
analysis["fontes"] = input_items
path = Path("data/analise-auto.json")
path.parent.mkdir(parents=True, exist_ok=True)
path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Análise atualizada em", path)
