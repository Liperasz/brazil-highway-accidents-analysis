#!/usr/bin/env python3
"""Verifica um relatório (PDF) contra o padrão. Uso: python3 verificar_relatorio.py relatorio.pdf"""
import sys, re, pdfplumber

FONTES_OK = ("LiberationSans", "Arial", "OpenSymbol", "SymbolMT")
erros, avisos = [], []
with pdfplumber.open(sys.argv[1]) as pdf:
    linhas = []
    em_refs = False
    for n, pg in enumerate(pdf.pages, 1):
        for l in pg.extract_text_lines(return_chars=True):
            chars = [c for c in l["chars"] if c["text"].strip()]
            if not chars:
                continue
            if not em_refs and all("Bold" in c["fontname"] for c in chars):
                em_refs = bool(re.search(r"^(\d+\.\s*)?refer", l["text"], re.I))
            linhas.append((n, l, chars, em_refs))
            for c in chars:
                f = c["fontname"].split("+")[-1]
                if not f.startswith(FONTES_OK):
                    erros.append(f"p{n} fonte proibida {f}: {l['text'][:50]}"); break
                if "Italic" in f or "Oblique" in f:
                    erros.append(f"p{n} itálico: {l['text'][:50]}"); break
                cor = c.get("non_stroking_color")
                if not em_refs and cor not in (None, (0,), [0], (0, 0, 0), [0, 0, 0], (0, 0, 0, 1), [0, 0, 0, 1], 0):
                    erros.append(f"p{n} texto colorido {cor}: {l['text'][:50]}"); break
            if re.search(r"\*\*|`|^#{1,6} |\[[^\]]+\]\(", l["text"]):
                erros.append(f"p{n} resto de markdown: {l['text'][:60]}")
            if "—" in l["text"]:
                avisos.append(f"p{n} travessão longo: {l['text'][:50]}")
            negr = [c for c in chars if "Bold" in c["fontname"]]
            if negr and len(negr) < len(chars) and not em_refs:
                erros.append(f"p{n} negrito no meio de texto: {l['text'][:60]}")

    # mede introdução e conclusão (linhas entre o título da seção e a próxima seção)
    def tamanho_secao(padrao):
        dentro, cont = False, 0
        for n, l, chars, _ in linhas:
            negrito = all("Bold" in c["fontname"] for c in chars)
            if negrito and re.match(padrao, l["text"], re.I):
                dentro = True; continue
            if dentro and negrito:
                break
            if dentro:
                cont += 1
        return cont
    i = tamanho_secao(r"^(1\.\s*)?introdu")
    c = tamanho_secao(r"^(\d\.\s*)?conclus")
    if i > 5: erros.append(f"introdução com {i} linhas (máx. 5)")
    if c > 10: erros.append(f"conclusão com {c} linhas (máx. 10)")
    print(f"introdução: {i} linhas | conclusão: {c} linhas")

    texto = " ".join(l["text"] for _, l, _, r in linhas if not r)
    for p in (r"\beu\b", r"\bfiz\b", r"\bachei\b", r"\bminha\b", r"\bmeu\b", r"\butilizei\b", r"\btestei\b", r"\bpra\b", r"\bdeu pra\b", r"\bnós\b", r"\ba gente\b", r"\bnosso", r"\bvou\b", r"\btenho\b", r"\bpude\b", r"\bconsegui\b"):
        for m in re.finditer(p, texto, re.I):
            erros.append(f"1ª pessoa/coloquial: ...{texto[max(0,m.start()-30):m.end()+30]}...")

for e in erros: print("ERRO:", e)
for a in avisos: print("AVISO:", a)
print("APROVADO" if not erros else f"REPROVADO ({len(erros)} erros)")
sys.exit(1 if erros else 0)
