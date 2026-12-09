import json
import math
from pathlib import Path
from interface.ponte_audio import PedalMonitorado
from processamento.cadeia_sinal import CadeiaSinal

RAIZ = Path(__file__).resolve().parents[1]


def salvar_preset(caminho, ponte):
    dados = {'versao': 1, 'ganho_in': ponte.ganho_in, 'ganho_out': ponte.ganho_out,
             'bypass': ponte.bypass, 'pedais': []}
    with ponte.trava:
        for pedal in ponte.cadeia:
            item = {'nome': pedal.item['nome'], 'modulo': pedal.item['modulo'],
                    'ativo': pedal.efeito.ativo, 'parametros': {}}
            if 'ir' in pedal.item:
                arquivo = Path(pedal.item['ir']).resolve()
                try:
                    arquivo = arquivo.relative_to(RAIZ)
                except ValueError:
                    pass
                item['ir'] = arquivo.as_posix()
            for chave, parametro in pedal.efeito.parametros.items():
                item['parametros'][chave] = float(parametro['valor'])
            dados['pedais'].append(item)
    with open(caminho, 'w', encoding='utf-8') as arquivo:
        json.dump(dados, arquivo, indent=4, ensure_ascii=False)


def numero(valor, minimo, maximo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError('Valor inválido no preset.')
    if not math.isfinite(valor) or not minimo <= valor <= maximo:
        raise ValueError('Valor fora dos limites no preset.')
    return valor


def carregar_preset(caminho, catalogo, taxa, buffer):
    with open(caminho, encoding='utf-8') as arquivo:
        dados = json.load(arquivo)
    if dados['versao'] != 1 or not isinstance(dados['pedais'], list):
        raise ValueError('Formato de preset inválido.')
    ganho_in = numero(dados['ganho_in'], -30, 12)
    ganho_out = numero(dados['ganho_out'], -30, 12)
    if not isinstance(dados['bypass'], bool):
        raise ValueError('Bypass inválido.')
    cadeia = CadeiaSinal()
    # Só troca a cadeia atual depois de carregar todos os pedais.
    for salvo in dados['pedais']:
        item = None
        if 'ir' in salvo and salvo['modulo'] == 'gabinete':
            arquivo = RAIZ / salvo['ir']
            if not arquivo.is_file():
                raise ValueError(f'Arquivo IR não encontrado: {arquivo}')
            item = {'nome': salvo['nome'], 'modulo': 'gabinete',
                    'categoria': 'Neural/IR', 'ir': str(arquivo)}
        else:
            for efeito in catalogo:
                if efeito['nome'] == salvo['nome'] and efeito['modulo'] == salvo['modulo']:
                    item = efeito
                    break
        if item is None:
            raise ValueError(f"Efeito não encontrado: {salvo['nome']}")
        pedal = PedalMonitorado(item, taxa, buffer)
        if not isinstance(salvo['ativo'], bool):
            raise ValueError('Estado de pedal inválido.')
        pedal.efeito.ativo = salvo['ativo']
        for chave, valor in salvo['parametros'].items():
            parametro = pedal.efeito.parametros[chave]
            valor = numero(valor, parametro['min'], parametro['max'])
            pedal.efeito.definir_parametro(chave, valor)
        cadeia.adicionar(pedal)
    return cadeia, ganho_in, ganho_out, dados['bypass']
