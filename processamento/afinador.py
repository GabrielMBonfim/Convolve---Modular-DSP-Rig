# Estima frequência fundamental, nota, erro em cents e espectro

'''
- nível de afinador comercial 
(autocorrelação não-viesada via FFT, interpolação parabólica, 
filtro em cascata mediana + EMA e interface visual colorida no terminal)
'''

import numpy as np

from scipy.signal import correlate

notas = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']

def frequencia_para_nota(freq):
    # padrao midi, fazer contas com números inteiros (68, 69, 70...) é mais fácil do que lidar direto com frequências quebradas
    
    midi = 69 + 12 * np.log2(freq / 440.0)      # 440Hz é 69, 12* oitavas p/ semitons, log2(freq / 440.0) calcula quantas oitavas a sua nota está longe de 440 Hz
    midi_alvo = round(midi)                     # arredonda p/ o numero mais proximo
    
    nome_nota = notas[midi_alvo % 12]
    oitava = (midi_alvo // 12) - 1              # -1 -> n0 comeca na oitava -1
    cents = (midi - midi_alvo) * 100
    
    return f"nota: {nome_nota}{oitava}, {cents:.2f}"
    
    
def desenhar_afinador(freq):
    """Retorna 3 linhas: leitura atual, barra visual [- | +] colorida e nota centralizada."""
    midi = 69 + 12 * np.log2(freq / 440.0)
    midi_alvo = round(midi)
    nome_nota = f"{notas[midi_alvo % 12]}{(midi_alvo // 12) - 1}"
    cents = (midi - midi_alvo) * 100

    VERDE = '\033[92m'
    AMARELO = '\033[93m'
    VERMELHO = '\033[91m'
    RESET = '\033[0m'

    # Barra com 31 posições: 15 à esquerda (-), centro (|), 15 à direita (+)
    barra = ['-'] * 31
    barra[15] = '|'

    cents_clamped = max(-50.0, min(50.0, cents))
    pos = int(round((cents_clamped + 50) / 100 * 30))

    if abs(cents) <= 3.0:
        barra[pos] = '●'
        barra_str = f"{VERDE}{''.join(barra)}{RESET}"      # barra inteira verde
    elif cents < 0:
        barra[pos] = f"{AMARELO}●{RESET}"                  # só a bolinha amarela
        barra_str = ''.join(barra)
    else:
        barra[pos] = f"{VERMELHO}●{RESET}"                 # só a bolinha vermelha
        barra_str = ''.join(barra)

    linha1 = f"nota: {nome_nota}, {cents:.2f}  ({freq:.1f} Hz)"
    linha2 = f"- [{barra_str}] +"
    linha3 = f"{nome_nota} ({cents:+.1f} cents)".center(37)

    return f"\033[3A\r{linha1}\033[K\n\r{linha2}\033[K\n\r{linha3}\033[K\n" 
    
    
def estimar_frequencia(sinal, taxa_amostragem=44100):    # nao usou a FFT, ver comentario
    '''
        Por que não usar a FFT simples para o afinador?
        1. Baixa resolução nos graves: com 4096 amostras a 44,1 kHz, cada "degrau" (bin)
        da FFT tem ~10,77 Hz. Nos graves (ex: Mi grave = 82,41 Hz), esse arredondamento
        gera erros grandes o suficiente para errar a nota (detectando F2 em vez de E2).
        2. Harmônicos da guitarra: em instrumentos reais, o 2º ou 3º harmônico muitas vezes
        tem mais energia que a frequência fundamental, enganando o pico máximo da FFT.

        Solução adotada: Autocorrelação no domínio do tempo. Ela mede a periodicidade
        exata da onda (período T em amostras), oferecendo alta precisão nas notas graves
        e maior resistência aos harmônicos da guitarra.
    '''
    espectro = np.fft.rfft(sinal)   # áudio só tem números reais, a rfft já descarta a metade espelhada e roda mais rapido
    magnitudes = np.abs(espectro)   # modulo da frequencia
    frequencias = np.fft.rfftfreq(len(sinal), 1 / taxa_amostragem)  # quantos Hz cada posição vale
    indice_pico = np.argmax(magnitudes) # devolve a posição onde está o maior número
    
    return frequencias[indice_pico]
    
    
def estimar_frequencia_autocorrelacao(sinal, taxa_amostragem=44100):
    
    # noise gate rms
    rms = np.sqrt(np.mean(sinal ** 2))
    if rms < 0.01:
        return None
     
    sinal = sinal - np.mean(sinal)      # remove o nivel dc, centraliza a onda
    corr = correlate(sinal, sinal, mode='full', method='fft')   # usa funcao do scipy que diminui as operacaoes matematicas, evita travamentos
    corr = corr[len(corr) // 2:]        # fica apenas com a parte positiva 
    
    corr = corr / np.arange(len(corr), 0, -1)  # tira a inclinação (autocorrelação não-viesada)
    
    lag_min = int(taxa_amostragem / 1200)   # (atraso mínimo, para notas agudas)
    lag_max = int(taxa_amostragem / 60)     # (atraso máximo, para notas graves)
    
    # resolver o primeiro vale em atraso 0
    diferenca = np.diff(corr)                       # saber onde a curva está descendo ou subindo
    vales = np.where(diferenca > 0)[0]  # fundo do primeiro vale
    
    if len(vales) == 0:         # trava p/ caso a curva so descer com algum ruido
        return None
    primeiro_vale = vales[0]
    
    lag_inicio = max(primeiro_vale, lag_min)        # inicio da busca
    janela = corr[lag_inicio:lag_max]          # fatia o vetor
    
    if len(janela) == 0:            # evita travar o callback com ValueErro
        return None
    
    melhor_lag = np.argmax(janela) + lag_inicio    # indice de maior pico + atraso, para atraso real
    
    # Interpolação parabólica para achar o pico real entre as amostras, correcao de cents comparado com pedaleira
    if 0 < melhor_lag < len(corr) - 1:      # dois ifs, garante ponto a esq e dir
        y_esq = corr[melhor_lag - 1]
        y_meio = corr[melhor_lag]
        y_dir = corr[melhor_lag + 1]

        if y_meio > y_esq and y_meio > y_dir:  # garante que é um pico real
            denominador = y_esq - 2 * y_meio + y_dir
            delta = 0.5 * (y_esq - y_dir) / denominador
            lag_exato = melhor_lag + delta
        else:
            lag_exato = melhor_lag
    else:
        lag_exato = melhor_lag
        
    if lag_exato <= 0:
        return None

    frequencia = taxa_amostragem / lag_exato   # converte o atraso em frequencia
    return frequencia
    

if __name__ == "__main__": # garante que o menu só rode quando executar diretamente

    print(frequencia_para_nota(440))
    print(frequencia_para_nota(442))
    print(frequencia_para_nota(82.41))

    # teste onda falsa usando FFT
    t = np.arange(4096) / 44100             # n de amostras em tempo em segundos
    sinal = np.sin(2 * np.pi * 82.41 * t)     # onda senoide
    freq_detectada = estimar_frequencia(sinal)
    print(f"frequencia detectada: {freq_detectada}")
    print(f"nota detectada: {frequencia_para_nota(freq_detectada)}")

    # teste com a autocorrelacao
    freq_corr = estimar_frequencia_autocorrelacao(sinal)
    print(f"\nfrequencia com autocorrelacao: {freq_corr}")
    print(f"nota detectada: {frequencia_para_nota(freq_corr)}")

    '''
    FFT errou a nota inteira (F2), enquanto a autocorrelação com a interpolação + autocorrelação não-viesada 
    cravou E2 com apenas -1.64 cents de desvio 
    — isso é imperceptível ao ouvido humano (o pequeno desvio acontece só porque o atraso 
    melhor_lag é um número inteiro de amostras: 534 dá 82,58 Hz e 535 dá 82,43 Hz)
    '''