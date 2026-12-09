# Efeitos de Convolução (IR): Simulador de Gabinete de Guitarra via FFT (Overlap-Add)

'''
    O Simulador de Gabinete aplica a Resposta ao Impulso (IR) de uma caixa acústica
    real sobre o sinal da guitarra usando Convolução Rápida no domínio da frequência.

    Conceitos de PDS aplicados:
    1. Teorema da Convolução:
       Convolução no tempo (x * h) == Multiplicação na frequência (FFT(x) * FFT(h))

    2. Método Overlap-Add (OLA) para tempo real:
       - Cada bloco de entrada tem tamanho N (ex: 512 amostras) e o IR tem tamanho M.
       - A convolução linear gera um sinal de tamanho L >= N + M - 1.
       - As primeiras N amostras vão para a saída de áudio.
       - As (M - 1) amostras restantes (a "cauda") são guardadas em self._overlap
         e somadas ao início do próximo bloco, mantendo a continuidade perfeita.
'''

import numpy as np
from scipy.io import wavfile
from scipy.signal import resample_poly
from math import gcd
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class SimuladorGabinete(EfeitoBase):
    """Carregador de Impulse Response (IR) em tempo real via FFT Overlap-Add."""

    def __init__(self, caminho_ir, taxa_amostragem=44100, tamanho_max_ir=2048):
        nome_arquivo = os.path.splitext(os.path.basename(caminho_ir))[0]
        super().__init__(f"IR: {nome_arquivo[:15]}", "Neural/IR", taxa_amostragem)

        self.parametros = {
            "level": {"valor": 1.0, "min": 0.0, "max": 2.0, "passo": 0.05, "unidade": "x"},
            "mix":   {"valor": 1.0, "min": 0.0, "max": 1.0, "passo": 0.05, "unidade": "%"},
        }

        # Carrega, converte e prepara o IR na memória
        self._ir = self._carregar_ir(caminho_ir, taxa_amostragem, tamanho_max_ir)
        self._M = len(self._ir)

        # Buffers inicializados dinamicamente no primeiro bloco (para aceitar qualquer blocksize)
        self._N = None
        self._L = None
        self._H_fft = None
        self._overlap = np.zeros(self._M - 1, dtype=np.float32)

    def _carregar_ir(self, caminho, taxa_alvo, tamanho_max):
        """Lê o arquivo .wav, converte para float32 mono, reamostra se necessário e normaliza."""
        if not os.path.exists(caminho):
            raise FileNotFoundError(f"Arquivo IR não encontrado: {caminho}")

        fs_ir, dados = wavfile.read(caminho)

        # Converte inteiros (16-bit/24-bit/32-bit) para float32 na faixa [-1.0, 1.0]
        if np.issubdtype(dados.dtype, np.integer):
            dados = dados.astype(np.float32) / np.iinfo(dados.dtype).max
        else:
            dados = dados.astype(np.float32)

        # Se o IR for estéreo, pega apenas o canal esquerdo (mono)
        if dados.ndim > 1:
            dados = dados[:, 0]

        # Reamostra automaticamente caso o IR seja 48 kHz e o projeto esteja em 44.1 kHz
        if fs_ir != taxa_alvo:
            divisor = gcd(int(taxa_alvo), int(fs_ir))
            up = int(taxa_alvo) // divisor
            down = int(fs_ir) // divisor
            dados = resample_poly(dados, up, down).astype(np.float32)

        # Corta para o tamanho máximo (2048 amostras ~= 46 ms, mais que suficiente para caixas)
        if len(dados) > tamanho_max:
            dados = dados[:tamanho_max]

        # Normaliza pelo pico da resposta em frequência (ganho máximo = 1.0 / 0 dB)
        # Evita boost excessivo nos graves/médios e elimina clipping digital
        pico_freq = np.max(np.abs(np.fft.rfft(dados)))
        if pico_freq > 1e-9:
            dados = dados / pico_freq

        return dados

    def _preparar_fft(self, tamanho_bloco):
        """Calcula o tamanho ideal da FFT (potência de 2 >= N + M - 1) e pré-calcula H[k]."""
        self._N = tamanho_bloco
        tamanho_minimo = self._N + self._M - 1
        self._L = 1 << (tamanho_minimo - 1).bit_length()  # próxima potência de 2

        # Pré-calcula a FFT do IR uma única vez (economiza muita CPU no callback)
        self._H_fft = np.fft.rfft(self._ir, n=self._L)
        self._overlap = np.zeros(self._M - 1, dtype=np.float32)

    def processar(self, bloco):
        level = self.parametros["level"]["valor"]
        mix = self.parametros["mix"]["valor"]
        num_amostras = len(bloco)

        if self._N != num_amostras:
            self._preparar_fft(num_amostras)

        # 1. Transforma o bloco atual da guitarra para o domínio da frequência (FFT real)
        X_fft = np.fft.rfft(bloco, n=self._L)

        # 2. Teorema da Convolução: multiplica os espectros e volta para o tempo (IFFT)
        conv = np.fft.irfft(X_fft * self._H_fft, n=self._L)

        # 3. Overlap-Add: soma a cauda guardada do bloco anterior no início deste bloco
        tam_cauda = self._M - 1
        conv[:tam_cauda] += self._overlap

        # 4. Guarda a nova cauda para o próximo bloco
        self._overlap = conv[num_amostras:num_amostras + tam_cauda].copy()

        # 5. Extrai apenas as N amostras válidas deste bloco
        sinal_cab = conv[:num_amostras]

        # 6. Mix e Level
        saida = (1.0 - mix) * bloco + (mix * sinal_cab)
        return saida * level

    def resetar(self):
        # Limpa a cauda residual da convolução
        self._overlap.fill(0.0)


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> Fuzz -> Todos os IRs) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive, Fuzz

    pasta_raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    pasta_irs = os.path.join(pasta_raiz, "recursos_arq_ext", "respostas_impulso")

    # Busca automaticamente os arquivos .wav na pasta (limita a 8 para caber nos 10 slots)
    arquivos_ir = []
    for raiz, _, arquivos in os.walk(pasta_irs):
        for arq in sorted(arquivos):
            if arq.lower().endswith(".wav"):
                arquivos_ir.append(os.path.join(raiz, arq))

    if not arquivos_ir:
        print(f"Nenhum arquivo .wav encontrado em:\n{pasta_irs}")
        sys.exit(1)

    overdrive = Overdrive()
    fuzz = Fuzz()
    fuzz.ativo = False

    # Cria um pedal para cada IR (só o primeiro começa ligado para não empilhar caixas)
    gabinetes = []
    for i, caminho in enumerate(arquivos_ir[:8]):
        cab = SimuladorGabinete(caminho)
        cab.ativo = (i == 0)
        gabinetes.append(cab)

    testar_efeito([overdrive, fuzz] + gabinetes)