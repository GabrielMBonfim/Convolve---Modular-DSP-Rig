import numpy as np
from audio import motor_audio


def abrir_stream(id_entrada, id_saida, canal, taxa=44100, api="Windows WDM-KS"):
    # Mesmas configurações do motor de áudio, com suporte a dispositivos mono.
    n_entrada = min(motor_audio.canais, motor_audio.sd.query_devices(id_entrada)['max_input_channels'])
    n_saida = min(motor_audio.canais, motor_audio.sd.query_devices(id_saida)['max_output_channels'])
    if not 0 <= canal < n_entrada or n_saida < 1:
        raise ValueError('Canal de áudio inválido.')

    # No WASAPI, abre apenas os canais de entrada necessários.
    latencia = 0.01
    if api == 'Windows WASAPI':
        n_entrada = canal + 1
        latencia = 'low'

    motor_audio.canal_entrada = canal
    motor_audio.buffer_afinador = np.zeros(4096)
    motor_audio.historico_freq.clear()
    motor_audio.freq_suave = None

    stream = motor_audio.sd.Stream(device=(id_entrada, id_saida),
                                 samplerate=taxa,
                                 blocksize=motor_audio.tamanho_buffer,
                                 channels=(n_entrada, n_saida),
                                 callback=motor_audio.callback, latency=latencia)
    # O afinador e os gráficos precisam da taxa real do stream.
    motor_audio.taxa_amostragem = stream.samplerate
    return stream


def atualizar_afinacao():
    # Repete a suavização do terminal sem alterar o código original do grupo.
    amostra = motor_audio.buffer_afinador.copy()
    freq = motor_audio.estimar_frequencia_autocorrelacao(amostra, motor_audio.taxa_amostragem)

    if freq is None:
        motor_audio.historico_freq.clear()
        motor_audio.freq_suave = None
        return None

    motor_audio.historico_freq.append(freq)
    if len(motor_audio.historico_freq) > 5:
        motor_audio.historico_freq.pop(0)

    freq_mediana = np.median(motor_audio.historico_freq)
    freq_suave = motor_audio.freq_suave
    if freq_suave is None or abs(freq_mediana - freq_suave) / freq_suave > 0.05:
        freq_suave = freq_mediana
    else:
        alpha = 0.3
        freq_suave = alpha * freq_mediana + (1 - alpha) * freq_suave

    motor_audio.freq_suave = freq_suave
    return freq_suave
