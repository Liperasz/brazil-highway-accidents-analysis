import sys
from pathlib import Path

import pytest

# os módulos do projeto ficam em src/ e os jobs Spark em spark/
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT / 'spark'))


# sessão Spark local para os testes; sem pyspark (ambiente do host) os testes Spark são pulados
@pytest.fixture(scope='session')
def spark():

    pytest.importorskip('pyspark')
    from common import get_spark

    session = get_spark('testes', local=True)
    yield session
    session.stop()
