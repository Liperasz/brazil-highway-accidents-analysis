import json
import os
import sys


# gera a versão em markdown de um relatório a partir do mesmo json usado no pdf (o texto fica idêntico)
def to_markdown(spec, output_path):

    lines = [f"# {spec['titulo']}", '', spec.get('autor', 'Felipe Fonseca'), '']

    for block in spec['blocos']:
        kind = block['t']

        if kind == 'secao':
            lines += [f"## {block['texto']}", '']
        elif kind == 'subsecao':
            lines += [f"### {block['texto']}", '']
        elif kind == 'p':
            lines += [block['texto'], '']
        elif kind == 'lista':
            lines += [f'- {item}' for item in block['itens']] + ['']
        elif kind == 'tabela':
            rows = [[cell.replace('|', '\\|') for cell in row] for row in block['linhas']]
            lines.append('| ' + ' | '.join(rows[0]) + ' |')
            lines.append('|' + '---|' * len(rows[0]))
            lines += ['| ' + ' | '.join(row) + ' |' for row in rows[1:]]
            lines += ['', block.get('legenda', ''), '']
        elif kind == 'imagem':

            # o caminho no json é relativo à raiz do projeto, no markdown fica relativo ao próprio arquivo
            image_path = os.path.relpath(block['caminho'], os.path.dirname(output_path))
            lines += [f"![{block.get('legenda', '')}]({image_path})", '', block.get('legenda', ''), '']
        elif kind == 'ref_abnt':
            lines += [f"{block['antes']}**{block['destaque']}**{block['depois']}", '']
        elif kind == 'ref':
            lines += [f"[{block['texto']}]({block['url']})" if block.get('url') else block['texto'], '']

    with open(output_path, 'w', encoding='utf-8') as file:
        file.write('\n'.join(lines).rstrip() + '\n')


if __name__ == '__main__':

    to_markdown(json.load(open(sys.argv[1], encoding='utf-8')), sys.argv[2])
