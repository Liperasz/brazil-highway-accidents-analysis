# cores, formatação pt-BR e template plotly do painel ("Observatório das BRs"); valores do .superdesign/design-system.md
import plotly.graph_objects as go
import plotly.io as pio

# superfícies e texto
BG, SIDEBAR, CARD = '#0b0f14', '#0f141b', '#121923'
BORDA, BORDA_HOVER = '#1f2a37', '#2b3a4d'
TEXTO, TEXTO_2, TEXTO_3 = '#e6edf3', '#8b98a5', '#5b6876'

# semântica fixa de cor em todo o painel
ÂMBAR = '#f5a524'
MORTOS = '#e5484d'
MULTAS, MULTAS_CLARO = '#3b82f6', '#60a5fa'
PARANA = '#2dd4bf'
NEUTRO = '#3a4757'
POSITIVO, NEGATIVO = '#3fb950', '#e5484d'

# escala sequencial para mapas e mapas de calor (escuro -> claro)
SEQUENCIAL = ['#1a2330', '#5a3a1e', '#b8611a', '#f5a524', '#ffe3a3']
# multas (azul) para escalas da fiscalização
SEQUENCIAL_AZUL = ['#1a2330', '#1e3a5f', '#2563a8', '#60a5fa', '#cfe3ff']

# tecnologias do desempenho
TECNOLOGIA = {'Spark': ÂMBAR, 'Spark SQL': ÂMBAR, 'PySpark-YARN': ÂMBAR, 'PostgreSQL': MULTAS_CLARO, 'MongoDB': PARANA,
              'polars': '#8b98a5', 'pandas': NEUTRO}
TECNOLOGIA_ROTULO = {'PySpark-YARN': 'PySpark'}

CORES = [ÂMBAR, MULTAS_CLARO, PARANA, MORTOS, '#8b98a5', '#b8611a', '#a78bfa', NEUTRO]

SANS = 'Inter, "Segoe UI", sans-serif'
MONO = '"JetBrains Mono", ui-monospace, monospace'


def fmt_int(n):
    """128055 -> '128.055'"""
    return f'{round(n):,}'.replace(',', '.')


def fmt_dec(x, casas=1):
    """3.4 -> '3,4'"""
    return f'{x:,.{casas}f}'.replace(',', '#').replace('.', ',').replace('#', '.')


def fmt_compacto(n):
    """92215555 -> '92,2 mi'; 4878875 -> '4,9 mi'; 128055 -> '128 mil'; 12300 -> '12,3 mil'; abaixo de mil, inteiro."""
    a = abs(n)
    if a >= 1e9:
        return fmt_dec(n / 1e9, 1) + ' bi'
    if a >= 1e6:
        return fmt_dec(n / 1e6, 1) + ' mi'
    if a >= 1e5:
        return fmt_int(n / 1e3) + ' mil'
    if a >= 1e3:
        return fmt_dec(n / 1e3, 1) + ' mil'
    return fmt_int(n)


def fmt_seg(s):
    """tempo em segundos com a unidade certa: 0,61 s / 4,5 s / 161 s / 26,3 min"""
    if s >= 600:
        return fmt_dec(s / 60, 1) + ' min'
    if s >= 100:
        return fmt_int(s) + ' s'
    return fmt_dec(s, 2 if s < 10 else 1) + ' s'


def _template():
    eixo = dict(gridcolor=BORDA, zerolinecolor=BORDA, linecolor=BORDA, tickfont=dict(color=TEXTO_2, size=11, family=MONO),
                title=dict(font=dict(color=TEXTO_2, size=12)), automargin=True, showline=False)
    t = go.layout.Template()
    t.layout = go.Layout(
        paper_bgcolor='rgba(0,0,0,0)', plot_bgcolor='rgba(0,0,0,0)', colorway=CORES,
        font=dict(family=SANS, color=TEXTO, size=12),
        xaxis=dict(eixo, showgrid=False), yaxis=eixo,
        legend=dict(font=dict(color=TEXTO_2, size=11), bgcolor='rgba(0,0,0,0)', orientation='h', yanchor='bottom', y=1.02, x=0),
        hoverlabel=dict(bgcolor='#0b0f14', bordercolor=BORDA_HOVER, font=dict(family=MONO, color=TEXTO, size=12)),
        margin=dict(l=8, r=8, t=24, b=8), title=dict(font=dict(size=14, color=TEXTO)),
        coloraxis=dict(colorbar=dict(outlinewidth=0, tickfont=dict(color=TEXTO_2, size=10, family=MONO), title=dict(font=dict(color=TEXTO_2))),
                       colorscale=[[i / (len(SEQUENCIAL) - 1), c] for i, c in enumerate(SEQUENCIAL)]),
        separators=',.',  # decimal vírgula, milhar ponto
    )
    t.data.scatter = [go.Scatter(line=dict(width=2))]
    return t


pio.templates['observatorio'] = _template()
pio.templates.default = 'observatorio'
