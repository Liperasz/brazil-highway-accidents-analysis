# harmonização do vocabulário do sistema antigo (BR-Brasil, 2007-2016) para o do BAT (2017+)
# valores que não aparecem no dicionário ficam como estão

ESTADO_FISICO = {
    'Morto': 'Óbito',
    'Ferido Leve': 'Lesões Leves',
    'Ferido Grave': 'Lesões Graves'
}

SEXO = {
    'M': 'Masculino',
    'F': 'Feminino'
}

# no BAT o uso do solo vem como "Sim" (urbano) e "Não" (rural)
USO_SOLO = {
    'Sim': 'Urbano',
    'Não': 'Rural'
}

CONDICAO_METEOROLOGICA = {
    'Ceu Claro': 'Céu Claro',
    'Nevoeiro/neblina': 'Nevoeiro/Neblina'
}

FASE_DIA = {
    'Plena noite': 'Plena Noite'
}

TIPO_ENVOLVIDO = {
    'Ciclista': 'Condutor',
    'Vítima': 'Outros',
    'Autor': 'Outros',
    'Proprietário de Carga': 'Outros',
    'Proprietário da CNH': 'Outros'
}

TIPO_VEICULO = {
    'Motocicletas': 'Motocicleta',
    'Caminhão-Trator': 'Caminhão-trator',
    'Caminhão-Tanque': 'Caminhão',
    'Microônibus': 'Micro-ônibus',
    'Semi-Reboque': 'Semireboque',
    'Carroça': 'Carroça-charrete',
    'Charrete': 'Carroça-charrete',
    'Bonde / Trem': 'Trem-bonde',
    'Carro-de-mao': 'Carro de mão',
    'Trator de esteiras': 'Trator de esteira',
    'Motor-Casa': 'Motor-casa',
    'Side-car': 'Outros',
    'Não identificado': None
}

TIPO_ACIDENTE = {
    'Colisão Transversal': 'Colisão transversal',
    'Saída de Pista': 'Saída de leito carroçável',
    'Colisão com objeto fixo': 'Colisão com objeto estático',
    'Colisão com objeto móvel': 'Colisão com objeto em movimento',
    'Atropelamento de pessoa': 'Atropelamento de Pedestre',
    'Atropelamento de animal': 'Atropelamento de Animal',
    'Queda de motocicleta / bicicleta / veículo': 'Queda de ocupante de veículo',
    'Danos Eventuais': 'Danos eventuais',
    'Derramamento de Carga': 'Derramamento de carga'
}

# grupo de tipo pra comparar os dois sistemas (o BAT separa colisão lateral e com objeto em subtipos)
TIPO_ACIDENTE_GRUPO = {
    'Colisão lateral mesmo sentido': 'Colisão lateral',
    'Colisão lateral sentido oposto': 'Colisão lateral',
    'Colisão com objeto estático': 'Colisão com objeto',
    'Colisão com objeto em movimento': 'Colisão com objeto',
    'Sinistro pessoal de trânsito': 'Eventos atípicos'
}

# as 11 causas do BR-Brasil e as 92 do BAT agrupadas em categorias comparáveis
CAUSA_GRUPO = {
    'Falta de atenção e reação': [
        'Falta de atenção', 'Falta de Atenção à Condução', 'Reação tardia ou ineficiente do condutor',
        'Ausência de reação do condutor', 'Condutor usando celular'
    ],
    'Velocidade': [
        'Velocidade incompatível', 'Velocidade Incompatível', 'Participar de racha'
    ],
    'Álcool e drogas do condutor': [
        'Ingestão de álcool', 'Ingestão de Álcool', 'Ingestão de álcool pelo condutor',
        'Ingestão de substâncias psicoativas pelo condutor', 'Ingestão de Substâncias Psicoativas'
    ],
    'Distância de segurança': [
        'Não guardar distância de segurança', 'Condutor deixou de manter distância do veículo da frente'
    ],
    'Ultrapassagem e contramão': [
        'Ultrapassagem indevida', 'Ultrapassagem Indevida', 'Transitar na contramão',
        'Manobra de mudança de faixa', 'Trafegar com motocicleta (ou similar) entre as faixas'
    ],
    'Desobediência à sinalização e às normas': [
        'Desobediência à sinalização', 'Desobediência às normas de trânsito pelo condutor',
        'Acessar a via sem observar a presença dos outros veículos', 'Desrespeitar a preferência no cruzamento',
        'Conversão proibida', 'Retorno proibido', 'Acesso irregular', 'Transitar no Acostamento',
        'Transitar no acostamento', 'Estacionar ou parar em local proibido',
        'Condutor desrespeitou a iluminação vermelha do semáforo', 'Transitar na calçada', 'Frear bruscamente',
        'Deixar de acionar o farol da motocicleta (ou similar)',
        'Condutor não acionou o farol baixo durante o dia em rodovias de pista simples', 'Modificação proibida'
    ],
    'Sono e condição do condutor': [
        'Dormindo', 'Condutor Dormindo', 'Mal súbito do condutor', 'Mal Súbito',
        'Transtornos Mentais (exceto suicidio)', 'Suicídio (presumido)'
    ],
    'Pedestre': [
        'Falta de Atenção do Pedestre', 'Entrada inopinada do pedestre', 'Pedestre andava na pista',
        'Pedestre cruzava a pista fora da faixa', 'Desobediência às normas de trânsito pelo pedestre',
        'Ingestão de álcool e/ou substâncias psicoativas pelo pedestre',
        'Pedestre - Ingestão de álcool/ substâncias psicoativas',
        'Ingestão de álcool ou de substâncias psicoativas pelo pedestre'
    ],
    'Defeito do veículo': [
        'Defeito mecânico em veículo', 'Defeito Mecânico no Veículo', 'Demais falhas mecânicas ou elétricas',
        'Avarias e/ou desgaste excessivo no pneu', 'Problema com o freio', 'Problema na suspensão',
        'Deficiência ou não Acionamento do Sistema de Iluminação/Sinalização do Veículo', 'Faróis desregulados',
        'Carga excessiva e/ou mal acondicionada'
    ],
    'Via e sinalização': [
        'Defeito na via', 'Defeito na Via', 'Pista Escorregadia', 'Acumulo de água sobre o pavimento',
        'Acumulo de areia ou detritos sobre o pavimento', 'Acumulo de óleo sobre o pavimento',
        'Objeto estático sobre o leito carroçável', 'Iluminação deficiente', 'Ausência de sinalização',
        'Curva acentuada', 'Falta de elemento de contenção que evite a saída do leito carroçável',
        'Deficiência do Sistema de Iluminação/Sinalização', 'Demais falhas na via', 'Falta de acostamento',
        'Pista esburacada', 'Sinalização da via insuficiente ou inadequada', 'Declive acentuado',
        'Acostamento em desnível', 'Afundamento ou ondulação no pavimento', 'Obras na pista',
        'Sinalização mal posicionada',
        'Área urbana sem a presença de local apropriado para a travessia de pedestres',
        'Restrição de Visibilidade', 'Restrição de visibilidade em curvas horizontais',
        'Restrição de visibilidade em curvas verticais', 'Desvio temporário', 'Obstrução na via',
        'Faixas de trânsito com largura insuficiente', 'Pista em desnível', 'Sistema de drenagem ineficiente',
        'Redutor de velocidade em desacordo', 'Sinalização encoberta', 'Semáforo com defeito'
    ],
    'Clima e ambiente': [
        'Chuva', 'Neblina', 'Fenômenos da Natureza', 'Demais Fenômenos da natureza', 'Fumaça'
    ],
    'Animais na pista': [
        'Animais na Pista'
    ],
    'Outras': [
        'Outras', 'Agressão Externa', 'Obstrução Via tentativa Assalto'
    ]
}
CAUSA_TO_GRUPO = {causa: grupo for grupo, causas in CAUSA_GRUPO.items() for causa in causas}

# municípios que a prf escreve com o nome antigo ou outra grafia: (uf, nome normalizado da prf) -> nome no ibge
MUNICIPALITY_FIXES = {
    ('MT', 'SANTO ANTONIO DO LEVERGER'): 'Santo Antônio de Leverger',
    ('SP', 'EMBU'): 'Embu das Artes',
    ('BA', 'MUQUEM DE SAO FRANCISCO'): 'Muquém do São Francisco',
    ('TO', 'FORTALEZA DO TABOCAO'): 'Tabocão',
    ('RJ', 'PARATI'): 'Paraty',
    ('PA', 'SANTA ISABEL DO PARA'): 'Santa Izabel do Pará',
    ('SC', 'PICARRAS'): 'Balneário Piçarras',
    ('PE', 'BELEM DE SAO FRANCISCO'): 'Belém do São Francisco',
    ('SC', 'SAO MIGUEL DOESTE'): 'São Miguel do Oeste',
    ('MT', 'POXOREO'): 'Poxoréu',
    ('BA', 'SANTA TERESINHA'): 'Santa Terezinha',
    ('RN', 'ACU'): 'Assú',
    ('CE', 'ITAPAGE'): 'Itapajé',
    ('RN', 'ARES'): 'Arez',
    ('PR', 'GOIO ERE'): 'Goioerê',
    ('PA', 'ELDORADO DOS CARAJAS'): 'Eldorado do Carajás',
    ('PB', 'SAO BENTO DE POMBAL'): 'São Bentinho',
    ('RN', 'AUGUSTO SEVERO'): 'Campo Grande',
    ('PR', 'VILA ALTA'): 'Alto Paraíso',
    ('RO', 'VILA NOVA DO MAMORE'): 'Nova Mamoré',
    ('RR', 'SAO LUIZ'): 'São Luiz do Anauá',
    ('SC', 'BARRA DO SUL'): 'Balneário Barra do Sul',
    ('SE', 'AMPARO DE SAO FRANCISCO'): 'Amparo do São Francisco',
    ('PB', 'SAO DOMINGOS DE POMBAL'): 'São Domingos',
    ('PB', 'SANTAREM'): 'Joca Claudino',
    ('RJ', 'CAMPOS DOS GOITACAZES'): 'Campos dos Goytacazes',
    ('SE', 'ITAPORANGA D AJUDA'): "Itaporanga d'Ajuda",
    ('BA', 'LUIZ EDUARDO MAGALHAES'): 'Luís Eduardo Magalhães',
    ('BA', 'CONCEICAO DE FEIRA'): 'Conceição da Feira',
    ('MG', 'GOUVEA'): 'Gouveia',
    ('RO', 'NOVA DO MAMORE'): 'Nova Mamoré',
    ('RO', 'ALVORADA DO OESTE'): "Alvorada D'Oeste",
    ('SC', 'HERVAL DO OESTE'): "Herval d'Oeste",
    ('PR', 'PEROLA DO OESTE'): "Pérola d'Oeste",
    ('MT', 'CONQUISTA DO OESTE'): "Conquista D'Oeste",
    ('MT', 'MIRASSOL DO OESTE'): "Mirassol d'Oeste",
    ('MT', 'GLORIA DO OESTE'): "Glória D'Oeste",
    ('MT', 'VILA BELA SANTISSIMA TRINDADE'): 'Vila Bela da Santíssima Trindade',
    ('AL', 'TANQUE D ARCA'): "Tanque d'Arca",
    ('PB', 'OLHO D AGUA'): "Olho d'Água",
    ('MA', 'OLHO D AGUA DAS CUNHAS'): "Olho d'Água das Cunhãs"
}


# ---- multas da PRF -------------------------------------------------------------------------------------------

# cabeçalho original (2007-2025) -> nome canônico; None = coluna ignorada no silver
FINES_COLUMN_MAP = {
    'dat_infracao': 'data', 'Data da Infração (DD/MM/AAAA)': 'data',
    'hora': 'hora', 'Hora Infração': 'hora',
    'Número do Auto': 'numero_auto',
    'tip_abordagem': 'abordagem', 'Indicador de Abordagem': 'abordagem',
    'ind_veiculo_estrangeiro': 'veiculo_estrangeiro', 'Indicador Veiculo Estrangeiro': 'veiculo_estrangeiro',
    'uf_infracao': 'uf', 'UF Infração': 'uf',
    'num_br_infracao': 'br', 'BR Infração': 'br',
    'num_km_infracao': 'km', 'Km Infração': 'km',
    'nom_municipio': 'municipio', 'Município': 'municipio',
    'cod_infracao': 'codigo_infracao', 'Código da Infração': 'codigo_infracao',
    'descricao_abreviada': 'descricao', 'Descrição Abreviada Infração': 'descricao',
    'enquadramento': 'enquadramento', 'Enquadramento da Infração': 'enquadramento',
    'med_considerada': 'medicao_considerada', 'Medição Considerada': 'medicao_considerada',
    'exc_verificado': 'excesso_verificado', 'Excesso Verificado': 'excesso_verificado',
    'especie': 'especie', 'Descrição Especie Veículo': 'especie',
    'Descrição Tipo Veículo': 'tipo_veiculo',
    # ignoradas
    'ind_assinou_auto': None, 'Assinatura do Auto': None,
    'ind_sentido_trafego': None, 'Sentido Trafego': None,
    'uf_placa': None, 'UF Placa': None,
    'data_inicio_vigencia': None, 'Início Vigência da Infração': None,
    'data_fim_vigencia': None, 'Fim Vigência Infração': None,
    'med_realizada': None, 'Medição Infração': None,
    'nome_veiculo_marca': None, 'Descrição Marca Veículo': None,
    'nom_modelo_veiculo': None, 'Descrição Modelo Veiculo': None,
    'Qtd Infrações': None
}

# artigo do CTB (com inciso quando preciso) -> grupo do Anuário; a busca tenta "artigo inciso" e depois só "artigo"
INFRACAO_GRUPO = {
    '218': 'Velocidade',
    '165': 'Alcoolemia',
    '165-A': 'Alcoolemia',
    '165 B': 'Demais',
    '191': 'Ultrapassagem',
    '199': 'Ultrapassagem',
    '202': 'Ultrapassagem',
    '203': 'Ultrapassagem',
    '211': 'Ultrapassagem',
    '244 I': 'Capacete',
    '244 II': 'Capacete',
    '244 X': 'Capacete',
    '244 XI': 'Capacete',
    '167': 'Cinto'
}

# tipo do veículo (multas 2022+ em caixa alta sem acento e acidentes no vocabulário BAT), comparado sem acento nem caixa;
# especie (PASSAGEIRO, CARGA...) NÃO entra aqui: é categoria do CTB, não tipo de veículo
VEICULO_GRUPO = {
    'AUTOMOVEL': 'Automóvel',
    'MOTOCICLETA': 'Motocicleta', 'MOTOCICLO': 'Motocicleta', 'MOTONETA': 'Motocicleta', 'CICLOMOTOR': 'Motocicleta',
    'CAMINHAO': 'Caminhão', 'CAMINHAO TRATOR': 'Caminhão', 'CAMINHAO TANQUE': 'Caminhão', 'SEMI REBOQUE': 'Caminhão', 'SEMIREBOQUE': 'Caminhão',
    'ONIBUS': 'Ônibus', 'MICROONIBUS': 'Ônibus', 'MICRO ONIBUS': 'Ônibus',
    'CAMINHONETE': 'Utilitário', 'CAMINHONETA': 'Utilitário', 'CAMIONETA': 'Utilitário', 'UTILITARIO': 'Utilitário',
    'BICICLETA': 'Bicicleta',
    'REBOQUE': 'Outros', 'MOTOR CASA': 'Outros', 'TRATOR DE RODAS': 'Outros', 'TRATOR DE ESTEIRA': 'Outros', 'TRATOR DE ESTEIRAS': 'Outros',
    'TRATOR MISTO': 'Outros', 'TRICICLO': 'Outros', 'QUADRICICLO': 'Outros', 'BONDE': 'Outros', 'TREM BONDE': 'Outros', 'CHARRETE': 'Outros',
    'CARROCA': 'Outros', 'CARROCA CHARRETE': 'Outros', 'CARRO DE MAO': 'Outros', 'SIDE CAR': 'Outros', 'CHASSI PLATAFORMA': 'Outros', 'OUTROS': 'Outros'
}
