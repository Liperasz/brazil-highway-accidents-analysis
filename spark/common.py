# utilidades compartilhadas dos jobs Spark da Parte 2 (sessão, caminhos do HDFS, schemas da bronze e log)
import os
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.types import StringType, StructField, StructType

HDFS = 'hdfs://namenode:9000'
BRONZE = f'{HDFS}/datalake/bronze'
SILVER = f'{HDFS}/datalake/silver'
GOLD = f'{HDFS}/datalake/gold'


def _string_schema(columns):

    return StructType([StructField(name, StringType(), True) for name in columns])


# colunas na ordem do cabeçalho dos CSVs da PRF (todas iguais entre os anos de cada conjunto); tudo texto, como na bronze da Parte 1
ACCIDENTS_BY_PERSON_SCHEMA = _string_schema([
    'id', 'pesid', 'data_inversa', 'dia_semana', 'horario', 'uf', 'br', 'km', 'municipio', 'causa_acidente',
    'tipo_acidente', 'classificacao_acidente', 'fase_dia', 'sentido_via', 'condicao_metereologica', 'tipo_pista',
    'tracado_via', 'uso_solo', 'id_veiculo', 'tipo_veiculo', 'marca', 'ano_fabricacao_veiculo', 'tipo_envolvido',
    'estado_fisico', 'idade', 'sexo', 'nacionalidade', 'naturalidade'
])

ACCIDENTS_ALL_CAUSES_SCHEMA = _string_schema([
    'id', 'pesid', 'data_inversa', 'dia_semana', 'horario', 'uf', 'br', 'km', 'municipio', 'causa_principal',
    'causa_acidente', 'ordem_tipo_acidente', 'tipo_acidente', 'classificacao_acidente', 'fase_dia', 'sentido_via',
    'condicao_metereologica', 'tipo_pista', 'tracado_via', 'uso_solo', 'id_veiculo', 'tipo_veiculo', 'marca',
    'ano_fabricacao_veiculo', 'tipo_envolvido', 'estado_fisico', 'idade', 'sexo', 'ilesos', 'feridos_leves',
    'feridos_graves', 'mortos', 'latitude', 'longitude', 'regional', 'delegacia', 'uop'
])

# multas: cabeçalho de 2023 em snake_case (usado pela tarefa das multas)
FINES_SCHEMA = _string_schema([
    'numero_auto', 'data_infracao', 'indicador_abordagem', 'assinatura_auto', 'sentido_trafego', 'uf_infracao',
    'br_infracao', 'km_infracao', 'municipio', 'indicador_veiculo_estrangeiro', 'uf_placa', 'descricao_especie_veiculo',
    'descricao_marca_veiculo', 'descricao_tipo_veiculo', 'descricao_modelo_veiculo', 'codigo_infracao',
    'descricao_abreviada_infracao', 'enquadramento_infracao', 'inicio_vigencia_infracao', 'fim_vigencia_infracao',
    'medicao_infracao', 'hora_infracao', 'medicao_considerada', 'excesso_verificado', 'qtd_infracoes'
])


# sessão Spark: no cluster (YARN, pequena) ou local para testes
def get_spark(app_name, local=False, hive=False):

    builder = SparkSession.builder.appName(app_name)

    if local:
        # os workers Python locais precisam enxergar src/ e spark/ (no YARN isso vem do --py-files)
        root = Path(__file__).resolve().parent.parent
        paths = [str(root / 'src'), str(root / 'spark'), os.environ.get('PYTHONPATH', '')]
        os.environ['PYTHONPATH'] = os.pathsep.join(p for p in paths if p)
        builder = builder.master('local[2]').config('spark.ui.enabled', 'false')
    builder = (
        builder.config('spark.sql.shuffle.partitions', '16')
        .config('spark.sql.legacy.timeParserPolicy', 'CORRECTED')
        .config('spark.sql.session.timeZone', 'UTC')
        .config('spark.ui.showConsoleProgress', 'false')
    )

    if hive:
        # catálogo (database dw) no metastore Derby embutido configurado no spark-defaults.conf (volume /metastore)
        builder = builder.enableHiveSupport()

    return builder.getOrCreate()


def log_entry(key, before, after, affected):

    return {'etapa': key, 'linhas_antes': int(before), 'linhas_depois': int(after), 'linhas_afetadas': int(affected)}
