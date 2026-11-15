import matplotlib as mpl
from cycler import cycler
from matplotlib.colors import LinearSegmentedColormap


# paleta categórica validada (ordem fixa, nunca reciclada)
COLORS = {
    'blue': '#2a78d6',
    'orange': '#eb6834',
    'aqua': '#1baf7a',
    'yellow': '#eda100',
    'magenta': '#e87ba4',
    'green': '#008300',
    'violet': '#6250d6',
    'red': '#e34948'
}
CATEGORICAL = list(COLORS.values())

# cor de contexto pra barras que não são o destaque (ex.: as outras ufs quando o paraná está em evidência)
CONTEXT = '#cfcdc6'

SURFACE = '#fcfcfb'
TEXT_PRIMARY = '#0b0b0b'
TEXT_SECONDARY = '#52514e'
GRID = '#e6e5e0'

# sequencial de um tom só (azul claro -> escuro) e divergente azul / cinza / vermelho
SEQUENTIAL = LinearSegmentedColormap.from_list(
    'sequential_blue',
    ['#cde2fb', '#9ec5f4', '#6da7ec', '#3987e5', '#256abf', '#184f95', '#0d366b']
)
DIVERGING = LinearSegmentedColormap.from_list(
    'diverging_blue_red',
    ['#184f95', '#6da7ec', '#f0efec', '#ec8a89', '#b53433']
)


# aplica o estilo padrão em todos os gráficos do matplotlib
def apply_style():

    mpl.rcParams.update({
        'figure.facecolor': SURFACE,
        'figure.dpi': 110,
        'figure.figsize': (10, 4.5),
        'axes.facecolor': SURFACE,
        'axes.edgecolor': GRID,
        'axes.labelcolor': TEXT_SECONDARY,
        'axes.titlecolor': TEXT_PRIMARY,
        'axes.titlesize': 12,
        'axes.titleweight': 'bold',
        'axes.titlelocation': 'left',
        'axes.spines.top': False,
        'axes.spines.right': False,
        'axes.grid': True,
        'axes.grid.axis': 'y',
        'axes.axisbelow': True,
        'axes.prop_cycle': cycler(color=CATEGORICAL),
        'grid.color': GRID,
        'grid.linewidth': 0.8,
        'lines.linewidth': 2,
        'lines.markersize': 6,
        'xtick.color': TEXT_SECONDARY,
        'ytick.color': TEXT_SECONDARY,
        'legend.frameon': False,
        'text.color': TEXT_PRIMARY,
        'font.size': 10
    })
