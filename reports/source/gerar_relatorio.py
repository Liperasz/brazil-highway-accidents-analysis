#!/usr/bin/env python3
"""Gera relatório no padrão Felipe Fonseca a partir de um JSON.
Uso: python3 gerar_relatorio.py entrada.json saida.docx [--odt] [--pdf]
"""
import json, re, subprocess, sys, os
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

PRETO = RGBColor(0, 0, 0)

def limpar(t):
    """Remove qualquer resquício de markdown. Texto sai puro."""
    t = re.sub(r"\*\*(.+?)\*\*", r"\1", t)
    t = re.sub(r"__(.+?)__", r"\1", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", t)
    t = re.sub(r"`{1,3}([^`]*)`{1,3}", r"\1", t)
    t = re.sub(r"^\s{0,3}#{1,6}\s+", "", t)
    t = re.sub(r"^\s*[-*+]\s+", "", t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1: \2", t)
    t = t.replace("—", "-").replace("–", "-")
    return re.sub(r"[ \t]+", " ", t).strip()

def fonte_run(run, nome, tam, negrito=False):
    run.font.name = nome
    run.font.size = Pt(tam)
    run.font.bold = negrito
    run.font.italic = False
    run.font.underline = False
    run.font.color.rgb = PRETO
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), nome)
    lang = OxmlElement("w:lang"); lang.set(qn("w:val"), "pt-BR"); rpr.append(lang)

def formato_par(p, alin, antes=0, depois=0, entrelinha=1.15):
    pf = p.paragraph_format
    pf.alignment = alin
    pf.space_before = Pt(antes)
    pf.space_after = Pt(depois)
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = entrelinha
    pf.first_line_indent = Cm(0)

def configurar_estilos(doc, F, corpo):
    for nome in ("Normal", "Heading 1", "Heading 2", "List Bullet", "Caption", "Title"):
        try:
            st = doc.styles[nome]
        except KeyError:
            continue
        st.font.name = F; st.font.color.rgb = PRETO; st.font.italic = False
        st.font.size = Pt(corpo)
        rpr = st.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rf.set(qn(a), F)
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
            if rf.get(qn(a)) is not None:
                del rf.attrib[qn(a)]

def bordas_tabela(tab):
    tblPr = tab._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for lado in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{lado}")
        e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:color"), "000000")
        b.append(e)
    tblPr.append(b)

def link(p, texto, url, F, tam):
    """Hiperlink só nas referências: azul-marinho sublinhado (padrão LibreOffice)."""
    rid = p.part.relate_to(url, "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
    h = OxmlElement("w:hyperlink"); h.set(qn("r:id"), rid)
    r = OxmlElement("w:r"); rpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"): rf.set(qn(a), F)
    cor = OxmlElement("w:color"); cor.set(qn("w:val"), "000080")
    u = OxmlElement("w:u"); u.set(qn("w:val"), "single")
    sz = OxmlElement("w:sz"); sz.set(qn("w:val"), str(tam * 2))
    for e in (rf, cor, u, sz): rpr.append(e)
    r.append(rpr); tx = OxmlElement("w:t"); tx.text = texto; tx.set(qn("xml:space"), "preserve")
    r.append(tx); h.append(r); p._p.append(h)

def gerar(spec, saida):
    F = spec.get("fonte", "Liberation Sans")
    C = spec.get("corpo", 11)                       # corpo 11 (padrão) ou 12
    T = {11: dict(tit=14, autor=12, sec=12, sub=11, ref=10, leg=10, tab=10),
         12: dict(tit=14, autor=12, sec=14, sub=12, ref=10, leg=10, tab=11)}[C]
    doc = Document()
    configurar_estilos(doc, F, C)
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21), Cm(29.7)
        s.left_margin = s.right_margin = Cm(spec.get("margem_lateral_cm", 3))
        s.top_margin = s.bottom_margin = Cm(spec.get("margem_vertical_cm", 2.5))

    def par(texto, tam, alin, negrito=False, antes=0, depois=0, estilo=None):
        p = doc.add_paragraph(style=estilo) if estilo else doc.add_paragraph()
        formato_par(p, alin, antes, depois)
        fonte_run(p.add_run(limpar(texto)), F, tam, negrito)
        return p

    J, E, Ctr = WD_ALIGN_PARAGRAPH.JUSTIFY, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER
    par(spec["titulo"], T["tit"], Ctr, True, 0, 6)
    par(spec.get("autor", "Felipe Fonseca"), T["autor"], Ctr, False, 0, 24)

    em_refs = False
    for b in spec["blocos"]:
        t = b["t"]
        if t == "secao":
            em_refs = bool(re.search(r"refer", b["texto"], re.I))
            par(b["texto"], T["sec"], E, True, 12, 6, "Heading 1")
        elif t == "subsecao":
            par(b["texto"], T["sub"], E, True, 10, 4, "Heading 2")
        elif t == "p":
            par(b["texto"], T["ref"] if em_refs else C, E if em_refs else J, False, 0, 4 if em_refs else 10)
        elif t == "ref_grupo":          # ex.: "Fontes principais:"
            par(b["texto"], T["ref"], E, False, 6, 2)
        elif t == "ref":
            if b.get("url"):
                p = doc.add_paragraph(); formato_par(p, E, 0, 4)
                link(p, limpar(b["texto"]), b["url"], F, T["ref"])
            else:
                par(b["texto"], T["ref"], E, False, 0, 4)
        elif t == "ref_abnt":
            # ABNT NBR 6023: esquerda, espaço simples, uma linha em branco entre referências,
            # título em negrito (único negrito fora de títulos), URL em texto puro e preto.
            p = doc.add_paragraph(); formato_par(p, E, 0, T["ref"], 1.0)
            for parte, neg in ((b.get("antes", ""), False), (b.get("destaque", ""), True), (b.get("depois", ""), False)):
                if parte:
                    fonte_run(p.add_run(parte.replace("**", "").replace("`", "")), F, T["ref"], neg)
        elif t == "lista":
            for i, item in enumerate(b["itens"]):
                p = doc.add_paragraph()
                formato_par(p, J, 0, 10 if i == len(b["itens"]) - 1 else 2)
                p.paragraph_format.left_indent = Cm(1.27)
                p.paragraph_format.first_line_indent = Cm(-0.63)
                fonte_run(p.add_run("●\t" + limpar(item)), F, C)
                p.paragraph_format.tab_stops.add_tab_stop(Cm(1.27))
        elif t == "tabela":
            linhas = b["linhas"]
            tab = doc.add_table(rows=len(linhas), cols=len(linhas[0]))
            tab.alignment = WD_TABLE_ALIGNMENT.CENTER
            if b.get("larguras_cm"):
                # a grade (gridCol) também precisa da largura, senão o LibreOffice divide igual
                for col, largura in zip(tab.columns, b["larguras_cm"]):
                    col.width = Cm(largura)
            bordas_tabela(tab)
            for r, linha in enumerate(linhas):
                for c, val in enumerate(linha):
                    cel = tab.cell(r, c); cel.text = ""
                    if b.get("larguras_cm"):
                        tab.autofit = False
                        cel.width = Cm(b["larguras_cm"][c])
                    p = cel.paragraphs[0]
                    formato_par(p, Ctr if r == 0 else E, 2, 2, 1.0)
                    fonte_run(p.add_run(limpar(str(val))), F, T["tab"], r == 0)
            if b.get("legenda"):
                par(b["legenda"], T["leg"], Ctr, False, 4, 12)
            else:
                doc.add_paragraph().paragraph_format.space_after = Pt(4)
        elif t == "imagem":
            p = doc.add_paragraph(); formato_par(p, Ctr, 6, 2, 1.0)
            p.add_run().add_picture(b["caminho"], width=Cm(b.get("largura_cm", 14)))
            if b.get("legenda"):
                par(b["legenda"], T["leg"], Ctr, False, 0, 12)
        else:
            raise ValueError(f"bloco desconhecido: {t}")
    doc.core_properties.author = spec.get("autor", "Felipe Fonseca")
    doc.core_properties.title = limpar(spec["titulo"])
    doc.save(saida)

def converter(docx, fmt):
    pasta = os.path.dirname(os.path.abspath(docx))
    subprocess.run(["soffice", "--headless", "--convert-to", fmt, "--outdir", pasta, docx],
                   check=True, capture_output=True)

if __name__ == "__main__":
    spec = json.load(open(sys.argv[1], encoding="utf-8"))
    gerar(spec, sys.argv[2])
    if "--odt" in sys.argv: converter(sys.argv[2], "odt")
    if "--pdf" in sys.argv: converter(sys.argv[2], "pdf")
