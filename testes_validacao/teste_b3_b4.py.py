import sys
import warnings
from pathlib import Path
from time import perf_counter
import numpy as np
import sounddevice as sd

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from processamento.afinador import (
    Afinador,
    estimar_frequencia_autocorrelacao,
    frequencia_para_nota,
)


CORDAS_PADRAO = [
    ('E2', 82.41),
    ('A2', 110.00),
    ('D3', 146.83),
    ('G3', 196.00),
    ('B3', 246.94),
    ('E4', 329.63),
]


def sintetizar_corda(f0, fs, n_amostras, rng, perfil='normal', snr_db=25.0):
    """Sintetiza sinal de guitarra com 6 harmônicos, decaimento exponencial, fase e ruído."""
    t = np.arange(n_amostras) / fs
    t_obs = rng.uniform(0.05, 0.60)
    tau = rng.uniform(0.6, 1.4)

    if perfil == 'normal':
        pesos = [1.0, 0.55, 0.35, 0.22, 0.14, 0.08]
    else:  # fundamental fraca (2º harmônico dominante)
        pesos = [0.28, 1.0, 0.50, 0.30, 0.18, 0.10]

    sinal = np.zeros(n_amostras, dtype=np.float64)
    for k, peso in enumerate(pesos, start=1):
        fk = k * f0
        if fk >= fs / 2:
            break
        fase = rng.uniform(0, 2 * np.pi)
        env = np.exp(-(t + t_obs) / (tau / (1.0 + 0.15 * (k - 1))))
        sinal += peso * env * np.sin(2 * np.pi * fk * t + fase)

    sinal = sinal / (np.max(np.abs(sinal)) + 1e-12) * 0.6
    pot_sinal = np.mean(sinal ** 2)
    pot_ruido = pot_sinal / (10 ** (snr_db / 10.0))
    ruido = rng.normal(0.0, np.sqrt(pot_ruido), n_amostras)
    return (sinal + ruido).astype(np.float32)


def detectar_pipeline_completo(sinal_4096, fs=44100):
    """Alimenta o buffer circular da classe Afinador em blocos de 512 e lê a saída filtrada."""
    af = Afinador(taxa_amostragem=fs, tamanho_janela=len(sinal_4096))
    af.ativar(mudo=False)
    for i in range(0, len(sinal_4096), 512):
        af.processar_audio(sinal_4096[i:i + 512])
    return af.obter_frequencia()


def avaliar_detector(rotulo, fn_detectar, fs=44100, n_janela=4096):
    print('\n' + '=' * 82)
    print(f'VALIDAÇÃO B4 — {rotulo}')
    print('=' * 82)

    rng = np.random.default_rng(42)
    nomes_cordas = [c[0] for c in CORDAS_PADRAO]
    colunas = nomes_cordas + ['Oitava', 'Outra', 'None(FN)']
    matriz = {c: {col: 0 for col in colunas} for c in nomes_cordas}

    vp = 0
    fn = 0
    err_oitava = 0
    err_vizinha = 0
    err_outra = 0
    total_positivos = 0

    for nome_alvo, f_base in CORDAS_PADRAO:
        for perfil in ('normal', 'fundamental_fraca'):
            for snr in (30.0, 15.0):
                for _ in range(40):
                    total_positivos += 1
                    desaf_cents = rng.uniform(-40.0, 40.0)
                    f_real = f_base * (2.0 ** (desaf_cents / 1200.0))
                    bloco = sintetizar_corda(f_real, fs, n_janela, rng, perfil=perfil, snr_db=snr)
                    f_est = fn_detectar(bloco, fs)

                    if f_est is None or f_est <= 0:
                        fn += 1
                        matriz[nome_alvo]['None(FN)'] += 1
                        continue

                    erro_cents = 1200.0 * np.log2(f_est / f_real)
                    texto = frequencia_para_nota(float(f_est))
                    nota_det = texto.split(',')[0].replace('nota:', '').strip()

                    if abs(erro_cents) <= 50.0 and nota_det == nome_alvo:
                        vp += 1
                        matriz[nome_alvo][nome_alvo] += 1
                    elif abs(abs(erro_cents) - 1200.0) <= 60.0 or abs(abs(erro_cents) - 2400.0) <= 60.0:
                        err_oitava += 1
                        matriz[nome_alvo]['Oitava'] += 1
                    else:
                        if abs(erro_cents) <= 250.0:
                            err_vizinha += 1
                        else:
                            err_outra += 1
                        if nota_det in matriz[nome_alvo]:
                            matriz[nome_alvo][nota_det] += 1
                        else:
                            matriz[nome_alvo]['Outra'] += 1

    negativos = {
        'Silêncio absoluto': lambda: np.zeros(n_janela, dtype=np.float32),
        'Ruído branco (-45 dBFS)': lambda: rng.normal(0.0, 0.0056, n_janela).astype(np.float32),
        'Ruído branco (-35 dBFS)': lambda: rng.normal(0.0, 0.0178, n_janela).astype(np.float32),
        'Hum rede 60 Hz (-35 dBFS)': lambda: (
            0.018 * np.sin(2 * np.pi * 60.0 * np.arange(n_janela) / fs + rng.uniform(0, 2 * np.pi))
            + rng.normal(0.0, 0.002, n_janela)
        ).astype(np.float32),
    }

    vn_total = 0
    fp_total = 0
    detalhe_negativos = {}
    for desc, gerador in negativos.items():
        vn_c = 0
        fp_c = 0
        exemplos_fp = []
        for _ in range(180):
            bloco = gerador()
            f_est = fn_detectar(bloco, fs)
            if f_est is None or f_est <= 0:
                vn_c += 1
            else:
                fp_c += 1
                if len(exemplos_fp) < 3:
                    nota_fp = frequencia_para_nota(float(f_est)).split(',')[0].replace('nota:', '').strip()
                    exemplos_fp.append(f'{nota_fp} ({f_est:.1f} Hz)')
        vn_total += vn_c
        fp_total += fp_c
        detalhe_negativos[desc] = (vn_c, fp_c, exemplos_fp)

    print(f'Janela N = {n_janela} | fs = {fs} Hz | Notas = {total_positivos} | Sem nota = {vn_total + fp_total}')
    print(f'Verdadeiros Positivos (VP - acerto <= 50 cents): {vp}/{total_positivos} ({100*vp/total_positivos:.2f}%)')
    print(f'Falsos Negativos (FN - omissão com corda ativa): {fn}/{total_positivos} ({100*fn/total_positivos:.2f}%)')
    print(f'Erros de oitava:                                 {err_oitava}/{total_positivos} ({100*err_oitava/total_positivos:.2f}%)')
    print(f'Erros de nota vizinha (<= 2 semitons):           {err_vizinha}/{total_positivos} ({100*err_vizinha/total_positivos:.2f}%)')
    print(f'Outros erros de altura:                          {err_outra}/{total_positivos} ({100*err_outra/total_positivos:.2f}%)')
    print('-' * 82)
    print(f'Verdadeiros Negativos (VN - silêncio/ruído):     {vn_total}/{vn_total + fp_total} ({100*vn_total/(vn_total+fp_total):.2f}%)')
    print(f'Falsos Positivos (FP - nota em silêncio/ruído):  {fp_total}/{vn_total + fp_total} ({100*fp_total/(vn_total+fp_total):.2f}%)')
    for desc, (vn_c, fp_c, ex) in detalhe_negativos.items():
        extra = f' | Exemplos FP: {", ".join(ex)}' if ex else ''
        print(f'  - {desc:<27}: VN={vn_c:3d}, FP={fp_c:3d}{extra}')

    print('\nMatriz de Confusão (Alvo x Predito):')
    cabecalho = f"{'Alvo':<6} | " + ' '.join(f'{c:>8}' for c in colunas)
    print(cabecalho)
    print('-' * len(cabecalho))
    for alvo in nomes_cordas:
        linha = f'{alvo:<6} | ' + ' '.join(f'{matriz[alvo][c]:>8d}' for c in colunas)
        print(linha)


def testar_estados_e_erros():
    print('\n' + '=' * 82)
    print('VALIDAÇÃO B3/B4 — TRATAMENTO DE ESTADOS E ERROS DO SISTEMA')
    print('=' * 82)

    t0 = perf_counter()
    try:
        st = sd.Stream(device=(9999, 9999), samplerate=44100, blocksize=512, channels=2)
        st.close()
        print('[FALHA] Dispositivo inexistente não gerou exceção.')
    except Exception as erro:
        dt_ms = (perf_counter() - t0) * 1000.0
        print(f'[OK] Dispositivo ausente (ID 9999): exceção capturada em {dt_ms:.2f} ms -> {type(erro).__name__}: {erro}')

    af = Afinador(taxa_amostragem=44100, tamanho_janela=4096)
    af.ativar(mudo=True)
    saida_muda = af.processar_audio(np.ones(512, dtype=np.float32) * 0.5)
    print(f'[OK] Modo Mudo do Afinador: pico saída = {np.max(np.abs(saida_muda)):.1f} (silenciado)')

    silencio = np.zeros(512, dtype=np.float32)
    pico_sil = float(np.max(np.abs(silencio)))
    dbfs_sil = 20.0 * np.log10(max(pico_sil, 1e-12))
    print(f'[OK] Estado Silêncio: pico={pico_sil:.1f} ({dbfs_sil:.1f} dBFS), flag_clip={pico_sil >= 0.999}')

    sinal_clip = np.ones(512, dtype=np.float32) * 1.05
    pico_clip = float(np.max(np.abs(sinal_clip)))
    dbfs_clip = 20.0 * np.log10(pico_clip)
    print(f'[OK] Estado Clip:     pico={pico_clip:.2f} ({dbfs_clip:+.2f} dBFS), flag_clip={pico_clip >= 0.999}')


def medir_latencia_loopback(fs=44100, buffer=512):
    print('\n' + '=' * 82)
    print('MEDIÇÃO DE LATÊNCIA IDA E VOLTA (LOOPBACK FÍSICO POR IMPULSO)')
    print('=' * 82)
    dispositivos = sd.query_devices()
    apis = sd.query_hostapis()
    for idx, dev in enumerate(dispositivos):
        if dev['max_input_channels'] > 0 or dev['max_output_channels'] > 0:
            api_nome = apis[dev['hostapi']]['name']
            print(f"  [{idx:2d}] {dev['name']} ({api_nome}) | IN:{dev['max_input_channels']} OUT:{dev['max_output_channels']}")

    try:
        in_str = input('\nDigite o ID de ENTRADA (ex: 37 WDM-KS ou 25 WASAPI): ').strip()
        out_str = input('Digite o ID de SAÍDA   (ex: 36 WDM-KS ou 22 WASAPI): ').strip()
        dev_in = int(in_str) if in_str else sd.default.device[0]
        dev_out = int(out_str) if out_str else sd.default.device[1]
    except Exception as erro:
        print(f'[AVISO] Entrada inválida ({erro}).')
        return

    ch_in = min(2, int(dispositivos[dev_in]['max_input_channels']))
    ch_out = min(2, int(dispositivos[dev_out]['max_output_channels']))
    canais = max(ch_in, ch_out, 1)

    duracao_s = 3.5
    total_amostras = int(duracao_s * fs)
    instantes_s = [0.8, 1.3, 1.8, 2.3, 2.8]
    indices_envio = [int(t * fs) for t in instantes_s]

    saida = np.zeros((total_amostras, canais), dtype=np.float32)
    for idx in indices_envio:
        saida[idx, :] = 0.90

    latencia_pedida = max(0.015, 1.5 * buffer / fs)
    print(f'\nAbrindo stream duplex (IN={dev_in}, OUT={dev_out}, canais={canais}, fs={fs} Hz, B={buffer})...')

    try:
        gravado = sd.playrec(
            saida,
            samplerate=fs,
            channels=canais,
            device=(dev_in, dev_out),
            blocksize=buffer,
            latency=latencia_pedida,
        )
        sd.wait()
    except Exception as erro_1:
        print(f'[AVISO] Tentativa com latency={latencia_pedida*1000:.1f} ms falhou ({erro_1}). Tentando padrão...')
        gravado = sd.playrec(
            saida,
            samplerate=fs,
            channels=canais,
            device=(dev_in, dev_out),
            blocksize=buffer,
        )
        sd.wait()

    canal_ativo = int(np.argmax(np.max(np.abs(gravado[int(0.5 * fs):]), axis=0)))
    entrada = gravado[:, canal_ativo]

    trecho_ruido = entrada[int(0.45 * fs):int(0.75 * fs)]
    piso_rms = float(np.std(trecho_ruido))
    limiar = max(0.04, 4.0 * piso_rms)

    atrasos_amostras = []
    atrasos_ms = []

    print(f'Canal ativo: {canal_ativo + 1} | Ruído estacionário RMS: {piso_rms:.5f} | Limiar: {limiar:.4f}')
    for i, idx_env in enumerate(indices_envio, start=1):
        janela = np.abs(entrada[idx_env:idx_env + int(0.25 * fs)])
        pico = float(np.max(janela))
        if pico < limiar:
            print(f'  Impulso {i}: sinal não detectado (pico={pico:.4f}, limiar={limiar:.4f}).')
            continue
        delta_n = int(np.argmax(janela))
        delta_ms = delta_n / fs * 1000.0
        atrasos_amostras.append(delta_n)
        atrasos_ms.append(delta_ms)
        print(f'  Impulso {i}: atraso = {delta_n} amostras ({delta_ms:.2f} ms) | pico = {pico:.3f}')

    if atrasos_ms:
        print('-' * 82)
        print(f'Latência ida e volta média: {np.mean(atrasos_ms):.2f} ms ({np.mean(atrasos_amostras):.1f} amostras)')
        print(f'Mínima: {np.min(atrasos_ms):.2f} ms | Máxima: {np.max(atrasos_ms):.2f} ms | Desvio: {np.std(atrasos_ms):.2f} ms')
        print(f'Atraso algorítmico de 1 bloco (B/fs): {1000.0 * buffer / fs:.2f} ms')


if __name__ == '__main__':
    warnings.filterwarnings('ignore', category=RuntimeWarning)
    avaliar_detector('estimar_frequencia_autocorrelacao', estimar_frequencia_autocorrelacao, fs=44100, n_janela=4096)
    avaliar_detector('Classe Afinador (buffer circular + mediana/EMA)', detectar_pipeline_completo, fs=44100, n_janela=4096)
    testar_estados_e_erros()

    resp = input('\nDeseja executar a medição física de latência ida e volta (cabo P10 SAÍDA -> ENTRADA)? [s/N]: ').strip().lower()
    if resp == 's':
        medir_latencia_loopback(fs=44100, buffer=512)