# Efeitos de Modulação: Tremolo (Modulação em Amplitude - AM)

'''
    Efeitos de modulação usam um LFO (Low Frequency Oscillator - oscilador de baixa frequência)
    para variar algum parâmetro do som ao longo do tempo (volume, afinação ou filtro).

    No Tremolo, o LFO varia o VOLUME (amplitude) da guitarra:
    - Domínio do tempo:      y[n] = x[n] * ganho_lfo[n]
    - Domínio da frequência: cria bandas laterais em (f_nota - f_lfo) e (f_nota + f_lfo)
    
    y[n] = x[n] * ( (1-D) + D*( 1+sen(θ[n]) )/2 )
    
'''

import numpy as np
import sys
import os

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class Tremolo(EfeitoBase):
    """Modulação em Amplitude (AM) usando um oscilador senoidal de baixa frequência (LFO)."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Tremolo", "Modulação", taxa_amostragem)
        self.parametros = {
            "velocidade":   {"valor": 5.0,  "min": 0.5, "max": 15.0, "passo": 0.5,  "unidade": "Hz"},
            "profundidade": {"valor": 0.75, "min": 0.0, "max": 1.0,  "passo": 0.05, "unidade": "%"},
            "level":        {"valor": 1.0,  "min": 0.0, "max": 2.0,  "passo": 0.05, "unidade": "x"},
        }
        # Memória da fase atual do LFO em radianos [0, 2*pi) para manter continuidade entre blocos
        self._fase = 0.0

    def processar(self, bloco):
        velocidade = self.parametros["velocidade"]["valor"]
        profundidade = self.parametros["profundidade"]["valor"]
        level = self.parametros["level"]["valor"]
        num_amostras = len(bloco)

        # 1. Calcula o passo angular (quantos radianos a senoide anda a cada amostra)
        #    Formula: delta_theta = 2 * pi * f_lfo / fs
        incremento_fase = 2.0 * np.pi * velocidade / self.taxa_amostragem

        # 2. Gera o vetor de fases para todas as 512 amostras deste bloco de uma vez (vetorizado)
        #    Formula: theta[n] = fase_atual + n * delta_theta
        fases = self._fase + np.arange(num_amostras) * incremento_fase

        # 3. Atualiza a fase para o próximo bloco, mantendo o ângulo entre 0 e 2*pi (evita overflow)
        self._fase = (self._fase + num_amostras * incremento_fase) % (2.0 * np.pi)

        # 4. Normaliza a senoide de [-1, 1] para [0, 1]
        #    Formula: lfo[n] = (1 + sin(theta[n])) / 2
        lfo = 0.5 * (1.0 + np.sin(fases))

        # 5. Aplica a profundidade (Depth)
        #    Formula: ganho[n] = (1 - D) + D * lfo[n]
        #    Se D = 0 -> ganho fica travado em 1.0 (sem efeito)
        #    Se D = 1 -> ganho oscila de 0.0 (silêncio total) até 1.0 (volume máximo)
        ganho_lfo = (1.0 - profundidade) + (profundidade * lfo)

        # 6. Modulação em Amplitude (multiplica o sinal da guitarra pelo envelope do LFO)
        return bloco * ganho_lfo * level

    def resetar(self):
        # Reinicia o ciclo do oscilador quando o pedal é desligado
        self._fase = 0.0


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> Tremolo) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive

    overdrive = Overdrive()
    overdrive.ativo = False  # começa desligado para você ouvir o Tremolo limpo primeiro
    tremolo = Tremolo()

    testar_efeito([overdrive, tremolo])