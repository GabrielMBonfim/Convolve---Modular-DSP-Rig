# Efeitos de Saturação (Waveshaping): Overdrive (Soft Clipping) e Fuzz (Hard Clipping)

'''
    Saturação é um processo não-linear: nós "esmagamos" os picos da onda da guitarra
    para gerar novos harmônicos (o som sujo do rock).

    Controles clássicos de pedal de guitarra:
    - ganho / fuzz : quantidade de distorção
    - tone         : filtro passa-baixas (controla o brilho / corta agudos estridentes)
    - level        : volume final de saída do pedal
'''

import numpy as np
from scipy.signal import lfilter
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


def aplicar_filtro_tone(sinal, freq_corte, taxa_amostragem, estado_zi):
    """
    Filtro passa-baixas de 1ª ordem (igual ao potenciômetro de Tone de um pedal analógico).
    Recebe e devolve 'estado_zi' para manter a continuidade entre blocos sem estalos.
    
    y[n] = a*x[n] + (1-a)*y[n-1]
    """
    # Calcula o coeficiente 'alpha' a partir da frequência de corte em Hz
    alpha = 1.0 - np.exp(-2.0 * np.pi * freq_corte / taxa_amostragem)
    b = [alpha]
    a = [1.0, -(1.0 - alpha)]

    # lfilter aplica o filtro em C (super rápido) e devolve o áudio + a memória para o próximo bloco
    sinal_filtrado, novo_estado = lfilter(b, a, sinal, zi=estado_zi)
    return sinal_filtrado, novo_estado


class Overdrive(EfeitoBase):
    """Saturação suave (Soft Clipping) estilo Gold Drive / Tube Screamer."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Overdrive", "Saturação", taxa_amostragem)
        self.parametros = {
            "ganho": {"valor": 6.0,    "min": 1.0,   "max": 25.0,   "passo": 1.0,   "unidade": "x"},
            "tone":  {"valor": 3500.0, "min": 800.0, "max": 8000.0, "passo": 300.0, "unidade": "Hz"},
            "level": {"valor": 0.5,    "min": 0.0,   "max": 1.5,    "passo": 0.05,  "unidade": "x"},
        }
        # Memória do filtro Tone (1 amostra de estado para não dar clique entre blocos)
        self._zi = np.zeros(1)

    def processar(self, bloco):
        ganho = self.parametros["ganho"]["valor"]
        tone = self.parametros["tone"]["valor"]
        level = self.parametros["level"]["valor"]

        # 1. Empurra o sinal e aplica Soft Clipping (tanh arredonda os picos suavemente)
        saturado = np.tanh(bloco * ganho)

        # 2. Aplica o Tone (corta os agudos excessivos gerados pela saturação)
        com_tone, self._zi = aplicar_filtro_tone(saturado, tone, self.taxa_amostragem, self._zi)

        # 3. Level: ajusta o volume final do pedal
        return com_tone * level

    def resetar(self):
        # Zera a memória do filtro quando o pedal é desligado
        self._zi = np.zeros(1)


class Fuzz(EfeitoBase):
    """Saturação extrema (Hard Clipping) estilo Big Muff."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Fuzz", "Saturação", taxa_amostragem)
        self.parametros = {
            "fuzz":  {"valor": 25.0,   "min": 5.0,   "max": 60.0,   "passo": 2.5,   "unidade": "x"},
            "tone":  {"valor": 2500.0, "min": 600.0, "max": 7000.0, "passo": 300.0, "unidade": "Hz"},
            "level": {"valor": 0.4,    "min": 0.0,   "max": 1.5,    "passo": 0.05,  "unidade": "x"},
        }
        self._zi = np.zeros(1)

    def processar(self, bloco):
        fuzz = self.parametros["fuzz"]["valor"]
        tone = self.parametros["tone"]["valor"]
        level = self.parametros["level"]["valor"]

        # 1. Empurra com ganho extremo e leve assimetria fixa (0.15) para dar som vintage rasgado
        assimetria = 0.15
        corte = 0.35
        sinal_empurrado = (bloco * fuzz) + assimetria

        # 2. Hard Clipping: corta seco no teto/chão e normaliza de volta para [-1, 1]
        ceifado = np.clip(sinal_empurrado, -corte, corte) / corte

        # 3. Remove o deslocamento DC causado pela assimetria
        offset_dc = np.clip(assimetria, -corte, corte) / corte
        sem_dc = ceifado - offset_dc

        # 4. Aplica o Tone para domar os agudos rasgados do Fuzz
        com_tone, self._zi = aplicar_filtro_tone(sem_dc, tone, self.taxa_amostragem, self._zi)

        # 5. Level: ajusta o volume final do pedal
        return com_tone * level

    def resetar(self):
        self._zi = np.zeros(1)


# --- TESTE DIRETO NA PEDALEIRA ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito

    overdrive = Overdrive()
    fuzz = Fuzz()
    fuzz.ativo = False  # começa com o Fuzz desligado

    testar_efeito([overdrive, fuzz])