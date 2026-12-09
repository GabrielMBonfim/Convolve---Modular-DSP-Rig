# Efeitos de Espaço: Reverb Algorítmico (Arquitetura de Schroeder / Freeverb)

'''
    O Reverb simula as reflexões acústicas de um ambiente (sala, igreja, caverna)
    combinando duas estruturas clássicas de PDS:

    1. 4 Filtros Pente com Amortecimento (Parallel Lowpass-Feedback Comb Filters):
       - Criam a cauda longa do reverb usando atrasos de tamanhos primos (evita som metálico).
       - Um filtro passa-baixas dentro do feedback simula a absorção natural dos agudos pelas paredes.
       - Fórmula: w[n] = x[n] + decay * LPF(w[n - M])

    2. 2 Filtros Passa-Tudo em Série (Series All-Pass Filters):
       - Resposta em magnitude plana (|H(w)| = 1 em todas as frequências), mas dispersam a fase.
       - Aumentam a densidade de ecos para deixar a cauda lisa e natural.
       - Fórmula: w[n] = x[n] + g * w[n - M]
                  y[n] = -g * w[n] + w[n - M]

    3. Mix aditiva (estilo pedal real):
       - Saída: y[n] = x[n] + mix * reverb[n]  (sinal seco da guitarra sempre em 100%)
'''

import numpy as np
from scipy.signal import lfilter
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class _FiltroPente:
    """Bloco interno: Comb Filter com buffer circular e filtro passa-baixas no feedback."""

    def __init__(self, atraso_amostras):
        self.atraso = atraso_amostras
        self.buffer = np.zeros(atraso_amostras, dtype=np.float32)
        self.ponteiro = 0
        self.zi = np.zeros(1)  # memória do filtro passa-baixas (damping)

    def processar(self, bloco, decay, alpha_lpf):
        n = len(bloco)
        indices = (self.ponteiro + np.arange(n)) % self.atraso

        # 1. Lê o áudio que foi gravado há exatamente 'self.atraso' amostras
        atrasado = self.buffer[indices].copy()

        # 2. Aplica o filtro passa-baixas (damping) no sinal que vai voltar pro feedback
        b = [alpha_lpf]
        a = [1.0, -(1.0 - alpha_lpf)]
        filtrado, self.zi = lfilter(b, a, atrasado, zi=self.zi)

        # 3. Grava a entrada atual somada ao eco amortecido
        self.buffer[indices] = bloco + (decay * filtrado)
        self.ponteiro = (self.ponteiro + n) % self.atraso

        return atrasado

    def resetar(self):
        self.buffer.fill(0.0)
        self.ponteiro = 0
        self.zi = np.zeros(1)


class _FiltroAllPass:
    """Bloco interno: All-Pass Filter para difusão (embaralha fase sem alterar frequências)."""

    def __init__(self, atraso_amostras, ganho=0.5):
        self.atraso = atraso_amostras
        self.ganho = ganho
        self.buffer = np.zeros(atraso_amostras, dtype=np.float32)
        self.ponteiro = 0

    def processar(self, bloco):
        n = len(bloco)
        indices = (self.ponteiro + np.arange(n)) % self.atraso

        # Lê w[n - M]
        atrasado = self.buffer[indices].copy()

        # Calcula w[n] = x[n] + g * w[n - M] e grava no buffer
        w = bloco + (self.ganho * atrasado)
        self.buffer[indices] = w
        self.ponteiro = (self.ponteiro + n) % self.atraso

        # Saída: y[n] = -g * w[n] + w[n - M]
        return (-self.ganho * w) + atrasado

    def resetar(self):
        self.buffer.fill(0.0)
        self.ponteiro = 0


class Reverb(EfeitoBase):
    """Reverb algorítmico estilo Hall/Room (4 Comb Filters em paralelo + 2 All-Pass em série)."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Reverb", "Espaço", taxa_amostragem)
        self.parametros = {
            "decay": {"valor": 0.80,   "min": 0.40,  "max": 0.96,   "passo": 0.03,  "unidade": "%"},
            "tone":  {"valor": 4000.0, "min": 800.0, "max": 10000.0, "passo": 400.0, "unidade": "Hz"},
            "mix":   {"valor": 0.40,   "min": 0.0,   "max": 1.0,    "passo": 0.05,  "unidade": "%"},
        }

        # Escala os atrasos caso a taxa de amostragem não seja 44100 Hz
        escala = taxa_amostragem / 44100.0

        # 4 Filtros Pente com tamanhos primos (> 512 amostras para manter 100% vetorizado)
        atrasos_comb = [int(a * escala) for a in (1117, 1361, 1493, 1619)]
        self._combs = [_FiltroPente(a) for a in atrasos_comb]

        # 2 Filtros All-Pass em série para suavizar e espalhar a cauda
        atrasos_allpass = [int(a * escala) for a in (557, 677)]
        self._allpasses = [_FiltroAllPass(a, ganho=0.5) for a in atrasos_allpass]

    def processar(self, bloco):
        decay = self.parametros["decay"]["valor"]
        tone = self.parametros["tone"]["valor"]
        mix = self.parametros["mix"]["valor"]

        # Coeficiente alpha do filtro passa-baixas interno (damping)
        alpha_lpf = 1.0 - np.exp(-2.0 * np.pi * tone / self.taxa_amostragem)

        # 1. Soma a saída dos 4 Filtros Pente em paralelo (divide por 4 para manter o volume controlado)
        soma_combs = np.zeros_like(bloco)
        for comb in self._combs:
            soma_combs += comb.processar(bloco, decay, alpha_lpf)
        sinal_wet = soma_combs * 0.25

        # 2. Passa pelos 2 Filtros All-Pass em série para criar difusão suave
        for ap in self._allpasses:
            sinal_wet = ap.processar(sinal_wet)

        # 3. Mix aditiva: guitarra original intacta + cauda do reverb por cima
        return bloco + (mix * sinal_wet)

    def resetar(self):
        for comb in self._combs:
            comb.resetar()
        for ap in self._allpasses:
            ap.resetar()


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> Delay -> Reverb) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive
    from processamento.efeitos.tempo import Delay

    overdrive = Overdrive()
    overdrive.ativo = False
    delay = Delay()
    delay.ativo = False
    reverb = Reverb()

    testar_efeito([overdrive, delay, reverb])