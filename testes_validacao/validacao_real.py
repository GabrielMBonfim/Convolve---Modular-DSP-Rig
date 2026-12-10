import sys
from pathlib import Path
import numpy as np
from scipy.io import wavfile

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from processamento.afinador import Afinador


PASTA_DADOS = Path(__file__).resolve().parent / 'dados'
if not PASTA_DADOS.exists():
    PASTA_DADOS = RAIZ / 'dados'

ENSAIOS = [
    ('E2', 82.41, ['E2_rep1_entrada.wav', 'E2_rep2_entrada.wav', 'E2_rep3_entrada.wav']),
    ('A2', 110.00, ['A2_rep1_entrada.wav', 'A2_rep2_entrada.wav', 'A2_rep3_entrada.wav']),
    ('D3', 146.83, ['D3_rep1_entrada.wav', 'D3_rep2_entrada.wav', 'D3_rep3_entrada.wav']),
    ('G3', 196.00, ['G3_rep1_entrada.wav', 'G3_rep2_entrada.wav', 'G3_rep3_entrada.wav']),
    ('B3', 246.94, ['B3_rep1_entrada.wav', 'B3_rep2_entrada.wav', 'B3_rep3_entrada.wav']),
    ('E4', 329.63, ['E4_rep1_entrada.wav', 'E4_rep2_entrada.wav', 'E4_rep3_entrada.wav']),
    ('E4 com ruído', 329.63, ['E4_ruido_entrada.wav']),
    ('E4 com clip', 329.63, ['E4_clip_entrada.wav']),
]


def carregar_wav_mono(caminho):
    fs, dados = wavfile.read(caminho)
    if dados.dtype == np.int16:
        sinal = dados.astype(np.float32) / 32768.0
    elif dados.dtype == np.int32:
        sinal = dados.astype(np.float32) / 2147483648.0
    elif dados.dtype == np.uint8:
        sinal = (dados.astype(np.float32) - 128.0) / 128.0
    else:
        sinal = dados.astype(np.float32)

    if sinal.ndim == 2:
        canal = int(np.argmax(np.sqrt(np.mean(sinal ** 2, axis=0))))
        sinal = sinal[:, canal]

    return int(fs), sinal


def analisar_arquivo(caminho, f_ref):
    fs, sinal = carregar_wav_mono(caminho)
    pico = float(np.max(np.abs(sinal)))
    rms_total = float(np.sqrt(np.mean(sinal ** 2)))
    duracao = len(sinal) / fs

    # Alimenta o Afinador exatamente como na interface (blocos de 512, leitura a cada ~35 ms)
    afinador = Afinador(taxa_amostragem=fs, tamanho_janela=4096)
    afinador.ativar(mudo=False)

    leituras = []
    passo_bloco = 512
    for idx_bloco, inicio in enumerate(range(0, len(sinal) - passo_bloco + 1, passo_bloco)):
        afinador.processar_audio(sinal[inicio:inicio + passo_bloco])
        if (idx_bloco + 1) % 3 == 0:
            freq = afinador.obter_frequencia()
            if freq is not None and freq > 0:
                leituras.append(float(freq))

    if not leituras:
        return {
            'arquivo': caminho.name,
            'fs': fs,
            'duracao': duracao,
            'pico': pico,
            'rms': rms_total,
            'n_leituras': 0,
            'f0': None,
            'std_frames': None,
            'erro_cents': None,
            'oitava': False,
        }

    # Descarta os primeiros 2 quadros de ataque transitório se houver leituras suficientes
    regime = np.array(leituras[2:] if len(leituras) > 5 else leituras, dtype=np.float64)
    erros_quadros = 1200.0 * np.log2(regime / f_ref)

    # Verifica se houve erro de oitava (~1200 cents) em algum quadro ou na mediana
    oitava = bool(np.any(np.abs(np.abs(erros_quadros) - 1200.0) <= 100.0) or np.any(np.abs(erros_quadros) > 600.0))

    f0_take = float(np.median(regime))
    std_frames = float(np.std(regime, ddof=1)) if len(regime) > 1 else 0.0
    erro_cents = float(1200.0 * np.log2(f0_take / f_ref))

    return {
        'arquivo': caminho.name,
        'fs': fs,
        'duracao': duracao,
        'pico': pico,
        'rms': rms_total,
        'n_leituras': len(regime),
        'f0': f0_take,
        'std_frames': std_frames,
        'erro_cents': erro_cents,
        'oitava': oitava,
    }


def fmt_br(valor, casas=2, sinal=False):
    if valor is None:
        return '---'
    formato = f'{{:{ "+" if sinal else "" }.{casas}f}}'
    return formato.format(valor).replace('.', ',')


def main():
    print(f'Pasta de dados: {PASTA_DADOS}\n')
    print('=' * 92)
    print('1. DIAGNÓSTICO POR ARQUIVO GRAVADO')
    print('=' * 92)

    resultados_tabela = []

    for rotulo, f_ref, arquivos in ENSAIOS:
        takes = []
        for nome_arq in arquivos:
            caminho = PASTA_DADOS / nome_arq
            # Se E4_clip_entrada não saturou, verifica E4_clip_saida como fallback
            if nome_arq == 'E4_clip_entrada.wav' and caminho.exists():
                _, s_tmp = carregar_wav_mono(caminho)
                if np.max(np.abs(s_tmp)) < 0.99:
                    alt = PASTA_DADOS / 'E4_clip_saida.wav'
                    if alt.exists():
                        caminho = alt

            if not caminho.exists():
                print(f'[AVISO] Arquivo não encontrado: {caminho}')
                continue

            info = analisar_arquivo(caminho, f_ref)
            takes.append(info)
            clip_str = 'CLIP' if info['pico'] >= 0.99 else 'ok'
            f0_str = f"{info['f0']:.2f} Hz" if info['f0'] is not None else 'None'
            err_str = f"{info['erro_cents']:+.2f} cents" if info['erro_cents'] is not None else '---'
            print(
                f"{info['arquivo']:<24} | fs={info['fs']} | {info['duracao']:.2f}s | "
                f"pico={info['pico']:.3f} ({clip_str}) | quadros={info['n_leituras']:2d} | "
                f"f0={f0_str:<10} | erro={err_str:<12} | oitava={'Sim' if info['oitava'] else 'Não'}"
            )

        validos = [t for t in takes if t['f0'] is not None]
        if not validos:
            resultados_tabela.append((rotulo, f_ref, None, None, None, 'Sim'))
            continue

        f0s = np.array([t['f0'] for t in validos], dtype=np.float64)
        f0_media = float(np.mean(f0s))
        if len(validos) > 1:
            desvio = float(np.std(f0s, ddof=1))
        else:
            # Para take único (ruído / clip), reporta o desvio temporal ao longo da sustentação
            desvio = validos[0]['std_frames']

        erro_medio_cents = float(1200.0 * np.log2(f0_media / f_ref))
        houve_oitava = 'Sim' if any(t['oitava'] for t in validos) else 'Não'
        resultados_tabela.append((rotulo, f_ref, f0_media, desvio, erro_medio_cents, houve_oitava))

    print('\n' + '=' * 92)
    print('2. RESUMO CONSOLIDADO PARA A TABELA (tab:real)')
    print('=' * 92)
    print(f"{'Corda':<15} | {'f_ref (Hz)':>10} | {'f0 média (Hz)':>13} | {'Desvio (Hz)':>11} | {'Erro (cents)':>12} | {'Oitava':>6}")
    print('-' * 92)
    for rotulo, f_ref, f0_m, desv, err_c, oit in resultados_tabela:
        print(
            f"{rotulo:<15} | {fmt_br(f_ref):>10} | {fmt_br(f0_m):>13} | "
            f"{fmt_br(desv):>11} | {fmt_br(err_c, sinal=True):>12} | {oit:>6}"
        )

    print('\n' + '=' * 92)
    print('3. LINHAS PRONTAS EM LATEX')
    print('=' * 92)
    for rotulo, f_ref, f0_m, desv, err_c, oit in resultados_tabela:
        print(
            f"{rotulo} & {fmt_br(f_ref)} & {fmt_br(f0_m)} & "
            f"{fmt_br(desv)} & {fmt_br(err_c, sinal=True)} & {oit} \\\\"
        )


if __name__ == '__main__':
    main()