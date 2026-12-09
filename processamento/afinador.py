# Estima frequência fundamental, nota, erro em cents e espectro

'''
- nível de afinador comercial 
(autocorrelação não-viesada via FFT, interpolação parabólica, 
filtro em cascata mediana + EMA e interface visual colorida no terminal)

MAPA DO ARQUIVO (como o afinador está organizado):

1. Conversão musical:
   - frequencia_para_nota(): converte Hz para nota musical (padrão MIDI) e desvio em cents.

2. Interface no terminal:
   - desenhar_tela_afinador(): monta o visor completo (cabeçalho com status MUDO/BYPASS e
     latência, moldura colorida, barra visual [- | +] de 31 posições e rodapé de atalhos).

3. Detecção de frequência (DSP):
   - estimar_frequencia(): método simples por FFT (mantido apenas para estudo/comparação).
   - estimar_frequencia_autocorrelacao(): método principal usado na prática — noise gate RMS,
     remoção de DC, autocorrelação não-viesada acelerada por FFT, busca após o 1º vale e
     interpolação parabólica para precisão em cents.

4. Controlador reutilizável (usado aqui e na bancada de efeitos):
   - class Afinador: guarda o buffer circular (4096 amostras sem recriar array no callback),
     aplica o filtro em cascata (Mediana + EMA) para estabilizar o ponteiro, controla o modo
     MUDO/BYPASS e atualiza a tela.

5. Execução independente (teste direto com a guitarra):
   - rodar_afinador(): seleciona entrada/saída de áudio, abre o stream do sounddevice, mede a
     latência e controla os atalhos de teclado ([M], [Q]/[Enter]).
   - if __name__ == "__main__": roda os testes matemáticos (FFT vs autocorrelação) e abre o
     afinador em tempo real.
'''
import os
import sys
import time
import shutil
import subprocess
import msvcrt
from collections import deque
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


def desenhar_tela_afinador(freq_filtrada, mudo=True, rodape=None, lat_in=None, lat_out=None):
    """Desenha a tela completa do afinador estilo pedaleira no terminal."""
    VERDE    = '\033[92m'
    AMARELO  = '\033[93m'
    VERMELHO = '\033[91m'
    CIANO    = '\033[96m'
    CINZA    = '\033[90m'
    RESET    = '\033[0m'

    term = shutil.get_terminal_size((100, 30))
    largura_term = term.columns
    altura_term = term.lines
    largura_barra = min(max(64, largura_term - 2), 84)

    # LED de saída igual ao de pedaleiras físicas (MUDO no palco ou BYPASS LIMPO)
    if mudo:
        status_saida = f"{VERMELHO}● MUDO{RESET}"
    else:
        status_saida = f"{VERDE}● BYPASS LIMPO{RESET}"

    saida = [
        "=" * largura_barra,
        f" {CIANO}CONVOLVE TUNER{RESET}  |  Autocorrelação FFT  |  Saída: {status_saida}",
        "=" * largura_barra,
        "",
    ]

    cor_borda = CINZA
    # A barra "- [31 posições] +" sempre tem 37 caracteres visíveis
    espaco_barra = " " * max(0, (largura_barra - 37) // 2)

    if freq_filtrada is None:
        linhas_visor = [
            f"{CINZA}{'nota: --      (--.- Hz)'.center(largura_barra)}{RESET}",
            f"{CINZA}{'- [---------------|---------------] +'.center(largura_barra)}{RESET}",
            f"{CINZA}{'---'.center(largura_barra)}{RESET}",
        ]
    else:
        midi = 69 + 12 * np.log2(freq_filtrada / 440.0)
        midi_alvo = round(midi)
        nome_nota = f"{notas[midi_alvo % 12]}{(midi_alvo // 12) - 1}"
        cents = (midi - midi_alvo) * 100

        # Barra com 31 posições: 15 à esquerda (-), centro (|), 15 à direita (+)
        barra = ['-'] * 31
        barra[15] = '|'

        cents_clamped = max(-50.0, min(50.0, cents))
        pos = int(round((cents_clamped + 50) / 100 * 30))

        if abs(cents) <= 3.0:
            cor_borda = VERDE
            barra[pos] = '●'
            barra_str = f"{VERDE}{''.join(barra)}{RESET}"      # barra inteira verde
        elif cents < 0:
            cor_borda = AMARELO
            barra[pos] = f"{AMARELO}●{RESET}"                  # só a bolinha amarela
            barra_str = ''.join(barra)
        else:
            cor_borda = VERMELHO
            barra[pos] = f"{VERMELHO}●{RESET}"                 # só a bolinha vermelha
            barra_str = ''.join(barra)

        linha1 = f"nota: {nome_nota}, {cents:.2f}  ({freq_filtrada:.1f} Hz)"
        linha2 = f"- [{barra_str}] +"
        linha3 = f"{nome_nota} ({cents:+.1f} cents)"

        linhas_visor = [
            linha1.center(largura_barra),
            espaco_barra + linha2,
            linha3.center(largura_barra),
        ]

    # Moldura alinhada exatamente na mesma largura do título da página
    saida.append(f"{cor_borda}╔{'═' * (largura_barra - 2)}╗{RESET}")
    saida.append("")
    saida.extend(linhas_visor)
    saida.append("")
    saida.append(f"{cor_borda}╚{'═' * (largura_barra - 2)}╝{RESET}")
    saida.append("")

    # Coloca a latência à esquerda do [M] Mudo/Bypass no rodapé
    prefixo_lat = (
        f"Latência: {lat_in:.1f}ms (in) / {lat_out:.1f}ms (out)  |  "
        if (lat_in is not None and lat_out is not None)
        else ""
    )

    saida.append("-" * largura_barra)
    if rodape is None:
        saida.append(f" {prefixo_lat}{CIANO}[M]{RESET} Mudo/Bypass")
        saida.append(f" {CIANO}[F] ou [Espaço]{RESET} Voltar à Pedaleira  |  [Q] Sair")
    else:
        saida.append(f" {prefixo_lat}{rodape.lstrip()}")
    saida.append("-" * largura_barra)

    # Garante que nunca imprima mais linhas que a altura do terminal
    saida = saida[:max(1, altura_term - 1)]

    # \033[H volta ao topo; \033[K limpa o resto de cada linha; \033[J limpa sobras abaixo
    conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
    sys.stdout.write(conteudo)
    sys.stdout.flush()
    
    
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


class Afinador:
    """Encapsula buffer circular, filtro mediana + EMA, estado mudo e tela do afinador."""

    def __init__(self, taxa_amostragem=44100, tamanho_janela=4096, alpha_ema=0.35):
        self.taxa_amostragem = taxa_amostragem
        self.tamanho_janela = tamanho_janela
        self.ativo = True
        self.mudo = False

        # Buffer circular para acumular as últimas 4096 amostras sem recriar array no callback
        self._buffer = np.zeros(tamanho_janela, dtype=np.float32)
        self._pos = 0

        # Filtro em cascata mediana + EMA para estabilizar o ponteiro
        self._hist_freq = deque(maxlen=5)
        self._freq_ema = None
        self._alpha_ema = alpha_ema
        self._frames_silencio = 0

    def resetar(self):
        """Limpa o buffer e o histórico de frequência (usado ao abrir o afinador)."""
        self._buffer.fill(0.0)
        self._pos = 0
        self._hist_freq.clear()
        self._freq_ema = None
        self._frames_silencio = 0

    def ativar(self, mudo=False):
        """Liga o afinador com buffer limpo."""
        self.resetar()
        self.mudo = mudo
        self.ativo = True

    def desativar(self):
        """Desliga o afinador."""
        self.ativo = False

    def alternar_mudo(self):
        """Alterna entre saída muda (palco) e bypass limpo."""
        self.mudo = not self.mudo

    def processar_audio(self, sinal):
        """Grava o bloco no buffer circular e retorna a saída (muda ou limpa)."""
        n = len(sinal)
        if n >= self.tamanho_janela:
            self._buffer[:] = sinal[-self.tamanho_janela:]
            self._pos = 0
        else:
            fim = self._pos + n
            if fim <= self.tamanho_janela:
                self._buffer[self._pos:fim] = sinal
            else:
                p1 = self.tamanho_janela - self._pos
                self._buffer[self._pos:] = sinal[:p1]
                self._buffer[:n - p1] = sinal[p1:]
            self._pos = fim % self.tamanho_janela

        if self.mudo:
            return np.zeros_like(sinal)
        return np.clip(sinal, -1.0, 1.0)

    def obter_frequencia(self):
        """Analisa o buffer atual e devolve a frequência suavizada (mediana + EMA)."""
        p = self._pos
        amostra = np.concatenate((self._buffer[p:], self._buffer[:p]))
        freq = estimar_frequencia_autocorrelacao(amostra, self.taxa_amostragem)

        if freq is None:
            self._frames_silencio += 1
            # Segura a última nota por ~200ms para não piscar entre palhetadas
            if self._frames_silencio >= 4:
                self._hist_freq.clear()
                self._freq_ema = None
        else:
            self._frames_silencio = 0
            # Se trocou de corda (salto > 1 semitom), reinicia o filtro para responder rápido
            if self._freq_ema is not None and abs(12 * np.log2(freq / self._freq_ema)) > 1.0:
                self._hist_freq.clear()
                self._freq_ema = None
            self._hist_freq.append(freq)
            freq_med = float(np.median(self._hist_freq))
            if self._freq_ema is None:
                self._freq_ema = freq_med
            else:
                self._freq_ema = self._alpha_ema * freq_med + (1.0 - self._alpha_ema) * self._freq_ema

        return self._freq_ema

    def atualizar_tela(self, rodape=None, lat_in=None, lat_out=None):
        """Calcula a nota atual e desenha a tela do afinador no terminal."""
        freq = self.obter_frequencia()
        desenhar_tela_afinador(freq, mudo=self.mudo, rodape=rodape, lat_in=lat_in, lat_out=lat_out)


def rodar_afinador(taxa_amostragem=44100, tamanho_buffer=512, canal_entrada=1):
    """Abre o áudio em tempo real rodando o afinador de forma independente."""
    import sounddevice as sd

    # volta um nível (de processamento/ para a raiz do projeto)
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    from audio.motor_audio import selecionar_dispositivo

    subprocess.run("", shell=True)  # habilita cores ANSI no Windows
    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    canais = 2

    afinador = Afinador(taxa_amostragem=taxa_amostragem)
    afinador.ativar(mudo=False)

    def callback(indata, outdata, frames, time_info, status):
        if status:
            pass  # evita print no meio da interface do terminal

        sinal_out = afinador.processar_audio(indata[:, canal_entrada])
        outdata[:, 0] = sinal_out
        outdata[:, 1] = sinal_out

    rodape_solo = " \033[96m[M]\033[0m Mudo/Bypass  |  [Q] ou [Enter] Sair"

    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem,
                   blocksize=tamanho_buffer, channels=canais,
                   callback=callback, latency=0.01) as stream:
        lat_in = stream.latency[0] * 1000
        lat_out = stream.latency[1] * 1000

        # Entra na tela alternativa e esconde o cursor (sem rolagem nem sujeira no histórico)
        sys.stdout.write('\033[?1049h\033[?25l')
        sys.stdout.flush()

        try:
            while True:
                if msvcrt.kbhit():
                    tecla = msvcrt.getch()
                    # Ignora teclas especiais de 2 bytes (setas, F1-F12, Delete)
                    if tecla in (b'\x00', b'\xe0'):
                        msvcrt.getch()
                        continue

                    tecla = tecla.lower()
                    if tecla in (b'q', b'\r', b'\x1b'):
                        break
                    elif tecla == b'm':
                        afinador.alternar_mudo()

                afinador.atualizar_tela(rodape=rodape_solo, lat_in=lat_in, lat_out=lat_out)
                time.sleep(0.05)
        finally:
            # Restaura o cursor e volta para a tela normal do terminal
            sys.stdout.write('\033[?25h\033[?1049l')
            sys.stdout.flush()
            print("Afinador encerrado.")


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

    rodar_afinador()