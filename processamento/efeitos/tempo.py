# Efeitos de Tempo: Delay (Linha de Atraso com Buffer Circular e Feedback)

'''
    O Delay armazena o áudio passado em um Buffer Circular (um vetor de tamanho fixo
    onde o ponteiro volta para o índice 0 quando chega ao final).

    Equação de diferenças (Feedback Comb Filter estilo pedal real):
    - Memória: w[n] = x[n] + feedback * w[n - M]
    - Saída:   y[n] = x[n] + mix * w[n - M]  (sinal seco sempre em 100%, eco somado por cima)
    Onde M = tempo_em_segundos * taxa_amostragem (atraso em amostras).
'''

import numpy as np
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class Delay(EfeitoBase):
    """Delay digital com buffer circular vetorizado, feedback e mix aditiva."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Delay", "Tempo", taxa_amostragem)
        self.parametros = {
            "tempo":    {"valor": 350.0, "min": 50.0, "max": 1000.0, "passo": 25.0, "unidade": "ms"},
            "feedback": {"valor": 0.45,  "min": 0.0,  "max": 0.85,   "passo": 0.05, "unidade": "%"},
            "mix":      {"valor": 0.40,  "min": 0.0,  "max": 1.0,    "passo": 0.05, "unidade": "%"},
        }
        # Buffer circular com folga para até 1.1 segundo de áudio (1000 ms + margem)
        self._tamanho_buffer = int(self.taxa_amostragem * 1.1)
        self._buffer = np.zeros(self._tamanho_buffer, dtype=np.float32)
        self._ponteiro = 0

    def processar(self, bloco):
        tempo_ms = self.parametros["tempo"]["valor"]
        feedback = self.parametros["feedback"]["valor"]
        mix = self.parametros["mix"]["valor"]
        num_amostras = len(bloco)

        # 1. Converte o tempo em milissegundos para número de amostras (M)
        atraso_amostras = int((tempo_ms / 1000.0) * self.taxa_amostragem)

        # 2. Lê o sinal atrasado M amostras atrás no buffer circular
        indices_leitura = (self._ponteiro - atraso_amostras + np.arange(num_amostras)) % self._tamanho_buffer
        sinal_atrasado = self._buffer[indices_leitura]

        # 3. Grava no buffer o sinal atual somado ao eco realimentado (feedback)
        indices_escrita = (self._ponteiro + np.arange(num_amostras)) % self._tamanho_buffer
        self._buffer[indices_escrita] = bloco + (feedback * sinal_atrasado)

        # 4. Avança o ponteiro de escrita para o próximo bloco
        self._ponteiro = (self._ponteiro + num_amostras) % self._tamanho_buffer

        # 5. Mix estilo pedal real: guitarra original em 100% + eco somado por cima
        return bloco + (mix * sinal_atrasado)

    def resetar(self):
        self._buffer.fill(0.0)
        self._ponteiro = 0


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> Tremolo -> Delay) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive
    from processamento.efeitos.modulacao import Tremolo

    overdrive = Overdrive()
    overdrive.ativo = False
    tremolo = Tremolo()
    tremolo.ativo = False
    delay = Delay()

    testar_efeito([overdrive, tremolo, delay])