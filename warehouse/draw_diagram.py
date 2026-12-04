# desenha a constelação de fatos do gold (mesmo modelo de warehouse/diagram.md) em reports/figures/part2/p2_diagrama_estrela.png
import sys
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / 'src'))
from plot_style import apply_style

# nome, atributos, centro (x, y), cor de fundo
FACT_COLOR = '#cfe3f1'
SHARED_COLOR = '#f3e3b8'
EXCLUSIVE_COLOR = '#e3e3e3'

BOXES = {
    'fato_acidente_pessoa': (['sk_tempo, sk_local, sk_trecho,', 'sk_veiculo, sk_causa, sk_perfil', 'id_acidente, pesid (degeneradas)', 'morto, ferido_grave, ferido_leve,', 'ileso (aditivas); idade, hora', 'ano (partição)'], (2.6, 5.0), FACT_COLOR),
    'fato_infracao': (['sk_tempo, sk_local, sk_trecho,', 'sk_veiculo, sk_infracao', 'qtd (aditiva); hora', 'excesso_verificado,', 'medicao_considerada', 'abordagem, veiculo_estrangeiro', 'ano (partição)'], (9.4, 5.0), FACT_COLOR),
    'dim_tempo': (['sk_tempo (aaaammdd)', 'data, ano, mes, trimestre', 'dia_semana, fim_de_semana'], (6.0, 8.6), SHARED_COLOR),
    'dim_local': (['sk_local', 'codigo_ibge, municipio', 'uf, regiao'], (6.0, 6.2), SHARED_COLOR),
    'dim_trecho': (['sk_trecho', 'uf, br', 'km_inicio, km_fim (10 km)'], (6.0, 3.8), SHARED_COLOR),
    'dim_veiculo': (['sk_veiculo', 'veiculo_grupo'], (6.0, 1.7), SHARED_COLOR),
    'dim_causa': (['sk_causa', 'causa, causa_grupo', 'tipo_acidente, tipo_grupo'], (0.1, 8.4), EXCLUSIVE_COLOR),
    'dim_perfil': (['sk_perfil', 'tipo_envolvido', 'faixa_etaria, sexo'], (0.1, 1.9), EXCLUSIVE_COLOR),
    'dim_infracao': (['sk_infracao', 'enquadramento, descricao', 'infracao_grupo'], (11.0, 8.4), EXCLUSIVE_COLOR),
}
SIZES = {'fato_acidente_pessoa': (3.6, 2.4), 'fato_infracao': (3.6, 2.7)}
LINKS = [
    ('dim_tempo', 'fato_acidente_pessoa'), ('dim_local', 'fato_acidente_pessoa'), ('dim_trecho', 'fato_acidente_pessoa'),
    ('dim_veiculo', 'fato_acidente_pessoa'), ('dim_causa', 'fato_acidente_pessoa'), ('dim_perfil', 'fato_acidente_pessoa'),
    ('dim_tempo', 'fato_infracao'), ('dim_local', 'fato_infracao'), ('dim_trecho', 'fato_infracao'),
    ('dim_veiculo', 'fato_infracao'), ('dim_infracao', 'fato_infracao'),
]


def draw():
    apply_style()
    fig, ax = plt.subplots(figsize=(12.5, 8.2))
    ax.set_xlim(-0.6, 14.0)
    ax.set_ylim(-0.2, 10.0)
    ax.axis('off')
    centers = {}
    for name, (lines, (x, y), color) in BOXES.items():
        width, height = SIZES.get(name, (2.7, 1.35))
        left, bottom = x, y - height / 2
        if name.startswith('fato'):
            left = x - width / 2 + 0.0
        else:
            left = x - width / 2 if name in ('dim_tempo', 'dim_local', 'dim_trecho', 'dim_veiculo') else x
        centers[name] = (left + width / 2, y, width, height)
        ax.add_patch(FancyBboxPatch((left, bottom), width, height, boxstyle='round,pad=0.02,rounding_size=0.08', facecolor=color, edgecolor='#333333', linewidth=1.1, zorder=3))
        ax.text(left + width / 2, y + height / 2 - 0.2, name, ha='center', va='center', fontsize=10.5, fontweight='bold', zorder=4)
        for index, line in enumerate(lines):
            ax.text(left + 0.1, y + height / 2 - 0.5 - index * 0.27, line, ha='left', va='center', fontsize=8.6, zorder=4)
    for dim, fact in LINKS:
        dx, dy, dw, dh = centers[dim]
        fx, fy, fw, fh = centers[fact]
        start = (dx + (dw / 2 if fx > dx else -dw / 2), dy)
        end = (fx - fw / 2 if fx > dx else fx + fw / 2, fy + (dy - fy) * 0.25)
        ax.plot([start[0], end[0]], [start[1], end[1]], color='#555555', linewidth=1.0, zorder=1)
    ax.text(6.3, 9.75, 'Constelação de fatos do gold: duas fatos compartilham as dimensões conformadas de tempo, local, trecho e veículo', ha='center', fontsize=11.5, fontweight='bold')
    for label, color, x in (('Fato', FACT_COLOR, 0.0), ('Dimensão compartilhada', SHARED_COLOR, 2.4), ('Dimensão exclusiva de uma fato', EXCLUSIVE_COLOR, 6.2)):
        ax.add_patch(FancyBboxPatch((x, 0.3), 0.35, 0.25, boxstyle='round,pad=0.01', facecolor=color, edgecolor='#333333', zorder=3))
        ax.text(x + 0.5, 0.42, label, va='center', fontsize=9)
    ax.text(13.9, 0.0, 'Fonte: elaboração própria a partir de warehouse/gold_dictionary.md', ha='right', fontsize=8, color='#555555')
    out = ROOT_DIR / 'reports' / 'figures' / 'part2' / 'p2_diagrama_estrela.png'
    fig.savefig(out, dpi=170, bbox_inches='tight', facecolor='white')
    print(out)


if __name__ == '__main__':
    draw()
