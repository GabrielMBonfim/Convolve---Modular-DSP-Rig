from pathlib import Path
import numpy as np
from scipy.io import wavfile


class Gravacao:
    def __init__(self, taxa, segundos=60):
        self.taxa = taxa
        self.entrada = np.zeros(taxa * segundos, dtype=np.float32)
        self.saida = np.zeros(taxa * segundos, dtype=np.float32)
        self.posicao = 0

    def adicionar(self, entrada, saida):
        n = min(len(entrada), len(self.entrada) - self.posicao)
        fim = self.posicao + n
        self.entrada[self.posicao:fim] = entrada[:n]
        self.saida[self.posicao:fim] = saida[:n]
        self.posicao = fim

    @property
    def cheia(self):
        return self.posicao == len(self.entrada)

    def salvar(self, caminho):
        base = Path(caminho).with_suffix('')
        for nome, sinal in [('entrada', self.entrada), ('saida', self.saida)]:
            dados = sinal[:self.posicao]
            # WAV mono de 16 bits, com a mesma taxa usada na captura.
            dados = np.round(np.clip(dados, -1, 1) * 32767).astype(np.int16)
            wavfile.write(str(base) + '_' + nome + '.wav', self.taxa, dados)
