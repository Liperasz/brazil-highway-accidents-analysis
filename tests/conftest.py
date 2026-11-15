import sys
from pathlib import Path


# os módulos do projeto ficam em src/
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
