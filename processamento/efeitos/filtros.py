# Efeitos de Filtro: Equalizador de 3 Bandas (Graves, Médios e Agudos)

'''
    O Equalizador de 3 Bandas usa três filtros IIR de 2ª ordem (Biquads) em série:
    1. Graves (Low Shelf  em  200 Hz): reforça ou atenua tudo abaixo de 200 Hz
    2. Médios (Peaking EQ em 1000 Hz): reforça ou atenua a região central da guitarra
    3. Agudos (High Shelf em 3500 Hz): reforça ou atenua tudo acima de 3500 Hz

    Equação de diferenças de cada Biquad:
    y[n] = b0*x[n] + b1*x[n-1] + b2*x[n-2] - a1*y[n-1] - a2*y[n-2]
    
    Detalhe do tempo real (_zi com 2 posições): Como o Biquad é um filtro de 2ª ordem 
    (ele olha 2 amostras para trás: $n-1$ e $n-2$), cada uma das 3 bandas precisa guardar 
    um vetor de memória np.zeros(2) para passar o estado de um bloco de 512 amostras 
    para o próximo sem estalos.
'''

import numpy as np
from scipy.signal import lfilter
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


def calcular_coeficientes_biquad(tipo, freq_corte, ganho_db, taxa_amostragem, Q=1.0):
    """
    Calcula os coeficientes (b, a) de um filtro Biquad (Audio EQ Cookbook).
    Se ganho_db == 0, retorna um filtro neutro (passa o sinal intacto).
    """
    if abs(ganho_db) < 1e-6:
        return np.array([1.0, 0.0, 0.0]), np.array([1.0, 0.0, 0.0])

    # Converte ganho de dB para amplitude linear (A = 10^(dB / 40))
    A = 10.0 ** (ganho_db / 40.0)
    # Frequência angular normalizada: w0 = 2 * pi * f0 / fs
    w0 = 2.0 * np.pi * freq_corte / taxa_amostragem
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)

    if tipo == "low_shelf":
        # Para filtros Shelf com inclinação padrão (S = 1), alpha = sin(w0) / sqrt(2)
        alpha = sin_w0 / np.sqrt(2.0)
        raiz_A = np.sqrt(A)

        b0 = A * ((A + 1) - (A - 1) * cos_w0 + 2 * raiz_A * alpha)
        b1 = 2 * A * ((A - 1) - (A + 1) * cos_w0)
        b2 = A * ((A + 1) - (A - 1) * cos_w0 - 2 * raiz_A * alpha)
        a0 = (A + 1) + (A - 1) * cos_w0 + 2 * raiz_A * alpha
        a1 = -2 * ((A - 1) + (A + 1) * cos_w0)
        a2 = (A + 1) + (A - 1) * cos_w0 - 2 * raiz_A * alpha

    elif tipo == "peaking":
        # Q controla a largura da banda (Q menor = curva mais larga e musical)
        alpha = sin_w0 / (2.0 * Q)

        b0 = 1.0 + alpha * A
        b1 = -2.0 * cos_w0
        b2 = 1.0 - alpha * A
        a0 = 1.0 + alpha / A
        a1 = -2.0 * cos_w0
        a2 = 1.0 - alpha / A

    elif tipo == "high_shelf":
        alpha = sin_w0 / np.sqrt(2.0)
        raiz_A = np.sqrt(A)

        b0 = A * ((A + 1) + (A - 1) * cos_w0 + 2 * raiz_A * alpha)
        b1 = -2 * A * ((A - 1) + (A + 1) * cos_w0)
        b2 = A * ((A + 1) + (A - 1) * cos_w0 - 2 * raiz_A * alpha)
        a0 = (A + 1) - (A - 1) * cos_w0 + 2 * raiz_A * alpha
        a1 = 2 * ((A - 1) - (A + 1) * cos_w0)
        a2 = (A + 1) - (A - 1) * cos_w0 - 2 * raiz_A * alpha

    else:
        raise ValueError(f"Tipo de filtro desconhecido: {tipo}")

    # Normaliza todos os coeficientes dividindo por a0 (padrão exigido pelo lfilter)
    b = np.array([b0, b1, b2]) / a0
    a = np.array([1.0, a1 / a0, a2 / a0])
    return b, a


class Equalizador3Bandas(EfeitoBase):
    """Equalizador gráfico/tonal de 3 bandas (Graves, Médios, Agudos) com filtros Biquad."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("EQ 3 Bandas", "Filtro", taxa_amostragem)
        self.parametros = {
            "graves": {"valor": 0.0, "min": -12.0, "max": 12.0, "passo": 1.0,  "unidade": "dB"},
            "medios": {"valor": 0.0, "min": -12.0, "max": 12.0, "passo": 1.0,  "unidade": "dB"},
            "agudos": {"valor": 0.0, "min": -12.0, "max": 12.0, "passo": 1.0,  "unidade": "dB"},
            "level":  {"valor": 1.0, "min": 0.0,   "max": 2.0,  "passo": 0.05, "unidade": "x"},
        }
        # Memória (estado zi) de cada um dos 3 filtros de 2ª ordem (2 amostras por filtro)
        self._zi_graves = np.zeros(2)
        self._zi_medios = np.zeros(2)
        self._zi_agudos = np.zeros(2)

    def processar(self, bloco):
        db_graves = self.parametros["graves"]["valor"]
        db_medios = self.parametros["medios"]["valor"]
        db_agudos = self.parametros["agudos"]["valor"]
        level = self.parametros["level"]["valor"]

        # 1. Estágio de Graves (Low Shelf em 200 Hz)
        b_g, a_g = calcular_coeficientes_biquad("low_shelf", 200.0, db_graves, self.taxa_amostragem)
        sinal, self._zi_graves = lfilter(b_g, a_g, bloco, zi=self._zi_graves)

        # 2. Estágio de Médios (Peaking EQ em 1000 Hz, Q = 1.0)
        b_m, a_m = calcular_coeficientes_biquad("peaking", 1000.0, db_medios, self.taxa_amostragem, Q=1.0)
        sinal, self._zi_medios = lfilter(b_m, a_m, sinal, zi=self._zi_medios)

        # 3. Estágio de Agudos (High Shelf em 3500 Hz)
        b_a, a_a = calcular_coeficientes_biquad("high_shelf", 3500.0, db_agudos, self.taxa_amostragem)
        sinal, self._zi_agudos = lfilter(b_a, a_a, sinal, zi=self._zi_agudos)

        return sinal * level

    def resetar(self):
        # Zera a memória dos 3 filtros quando o pedal é desligado
        self._zi_graves = np.zeros(2)
        self._zi_medios = np.zeros(2)
        self._zi_agudos = np.zeros(2)


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> EQ 3 Bandas) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive

    overdrive = Overdrive()
    overdrive.ativo = False  # começa limpo para você ouvir o EQ puro, depois testa com Drive!
    eq = Equalizador3Bandas()

    testar_efeito([overdrive, eq])