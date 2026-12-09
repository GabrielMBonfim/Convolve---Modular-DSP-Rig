# Efeitos de Dinâmica: Noise Gate (Porta de Ruído)

'''
    Efeitos de dinâmica controlam o volume do sinal automaticamente com base
    na própria amplitude (energia RMS em dB) da guitarra.

    1. Noise Gate (corta sinais ABAIXO do threshold):
       - Se L_dB >= threshold -> ganho_alvo = 1.0 (ataque abre a porta)
       - Se L_dB <  threshold -> ganho_alvo = 0.0 (release fecha a porta)

    2. Compressor (reduz sinais ACIMA do threshold):
       - Se L_dB > threshold -> L_out = T + (L_dB - T) / ratio
         Redução em dB: G_dB = L_out - L_dB  ->  ganho_alvo = 10^(G_dB / 20)
       - Se L_dB <= threshold -> ganho_alvo = 1.0
       - Ataque atua quando o ganho CAI (comprimindo); Release quando SOBE (soltando).
       - Level (Makeup Gain) compensa a perda de volume e traz o sustain das notas fracas.
       
    No Gate, o Ataque é quando o ganho sobe (porta abrindo). 
    No Compressor, o Ataque é quando o ganho desce (compressor agindo para segurar a palhetada), 
    e o Release é quando o ganho sobe de volta para 1.0 (soltando o som)
'''

import numpy as np
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class NoiseGate(EfeitoBase):
    """Porta de ruído baseada em detecção RMS com controle suave de Ataque e Release."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Noise Gate", "Dinâmica", taxa_amostragem)
        self.parametros = {
            "threshold": {"valor": -45.0, "min": -70.0, "max": -10.0, "passo": 2.0,  "unidade": "dB"},
            "ataque":    {"valor": 5.0,   "min": 1.0,   "max": 50.0,  "passo": 2.0,  "unidade": "ms"},
            "release":   {"valor": 120.0, "min": 20.0,  "max": 500.0, "passo": 20.0, "unidade": "ms"},
        }
        # Memória do ganho atual da porta (entre 0.0 = fechada e 1.0 = aberta)
        self._ganho_atual = 0.0

    def processar(self, bloco):
        threshold = self.parametros["threshold"]["valor"]
        ataque_ms = self.parametros["ataque"]["valor"]
        release_ms = self.parametros["release"]["valor"]
        num_amostras = len(bloco)

        # 1. Calcula o nível RMS (energia média) do bloco atual
        #    Soma 1e-12 para evitar log10(0) caso o sinal seja silêncio absoluto
        #    Formula: RMS = sqrt(media(x[n]^2))
        rms = np.sqrt(np.mean(bloco ** 2)) + 1e-12

        # 2. Converte a amplitude linear para decibéis (dBFS, onde 0 dB é o máximo)
        #    Formula: dB = 20 * log10(RMS)
        nivel_db = 20.0 * np.log10(rms)

        # 3. Decide o alvo da porta: aberta (1.0) ou fechada (0.0)
        ganho_alvo = 1.0 if nivel_db >= threshold else 0.0

        # 4. Calcula a suavização exponencial baseada no tempo deste bloco (dt = N / fs)
        #    Se o ganho precisa subir -> usa o tempo de 'ataque' (rápido para não comer a palhetada)
        #    Se o ganho precisa cair  -> usa o tempo de 'release' (suave para não cortar o sustain)
        dt = num_amostras / self.taxa_amostragem
        tau = (ataque_ms if ganho_alvo > self._ganho_atual else release_ms) / 1000.0

        # Formula do filtro de 1ª ordem: alpha = 1 - exp(-dt / tau)
        alpha = 1.0 - np.exp(-dt / max(tau, 1e-6))
        proximo_ganho = self._ganho_atual + alpha * (ganho_alvo - self._ganho_atual)

        # 5. Gera uma rampa linear amostra a amostra dentro do bloco
        #    Evita "escadinhas" entre blocos que gerariam cliques de alta frequência
        rampa_ganho = np.linspace(self._ganho_atual, proximo_ganho, num_amostras)

        # 6. Salva o ganho final para continuar exatamente daqui no próximo bloco
        self._ganho_atual = proximo_ganho

        return bloco * rampa_ganho

    def resetar(self):
        # Fecha a porta ao resetar o pedal
        self._ganho_atual = 0.0


class Compressor(EfeitoBase):
    """Compressor de faixa dinâmica baseado em detecção RMS com Makeup Gain."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Compressor", "Dinâmica", taxa_amostragem)
        self.parametros = {
            "threshold": {"valor": -24.0, "min": -50.0, "max": 0.0,   "passo": 2.0,  "unidade": "dB"},
            "ratio":     {"valor": 4.0,   "min": 1.0,   "max": 20.0,  "passo": 1.0,  "unidade": ":1"},
            "ataque":    {"valor": 10.0,  "min": 1.0,   "max": 100.0, "passo": 5.0,  "unidade": "ms"},
            "release":   {"valor": 150.0, "min": 20.0,  "max": 500.0, "passo": 20.0, "unidade": "ms"},
            "level":     {"valor": 1.4,   "min": 0.5,   "max": 3.0,   "passo": 0.1,  "unidade": "x"},
        }
        # Memória do ganho atual de compressão (começa em 1.0 = sem compressão)
        self._ganho_atual = 1.0

    def processar(self, bloco):
        threshold = self.parametros["threshold"]["valor"]
        ratio = self.parametros["ratio"]["valor"]
        ataque_ms = self.parametros["ataque"]["valor"]
        release_ms = self.parametros["release"]["valor"]
        level = self.parametros["level"]["valor"]
        num_amostras = len(bloco)

        # 1. Calcula o nível RMS do bloco e converte para dB
        #    Formula: dB = 20 * log10(sqrt(media(x[n]^2)))
        rms = np.sqrt(np.mean(bloco ** 2)) + 1e-12
        nivel_db = 20.0 * np.log10(rms)

        # 2. Calcula o ganho alvo de compressão
        if nivel_db > threshold:
            # Reduz apenas o que passou do threshold na proporção 1/ratio
            # Formula: L_out = T + (L_in - T) / R
            nivel_comprimido_db = threshold + (nivel_db - threshold) / ratio
            reducao_db = nivel_comprimido_db - nivel_db  # valor negativo
            ganho_alvo = 10.0 ** (reducao_db / 20.0)
        else:
            ganho_alvo = 1.0

        # 3. Suavização exponencial (Ataque quando o ganho CAI, Release quando SOBE)
        dt = num_amostras / self.taxa_amostragem
        tau = (ataque_ms if ganho_alvo < self._ganho_atual else release_ms) / 1000.0

        # Formula do filtro de 1ª ordem: alpha = 1 - exp(-dt / tau)
        alpha = 1.0 - np.exp(-dt / max(tau, 1e-6))
        proximo_ganho = self._ganho_atual + alpha * (ganho_alvo - self._ganho_atual)

        # 4. Rampa linear dentro do bloco para evitar cliques/estalos
        rampa_ganho = np.linspace(self._ganho_atual, proximo_ganho, num_amostras)
        self._ganho_atual = proximo_ganho

        # 5. Aplica a compressão e o Makeup Gain (level)
        return bloco * rampa_ganho * level

    def resetar(self):
        self._ganho_atual = 1.0


# --- TESTE DIRETO NA PEDALEIRA (Noise Gate -> Compressor -> Overdrive) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive

    gate = NoiseGate()
    gate.ativo = False
    compressor = Compressor()
    overdrive = Overdrive()
    overdrive.ativo = False

    testar_efeito([gate, compressor, overdrive])