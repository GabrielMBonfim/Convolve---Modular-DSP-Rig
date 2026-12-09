# Efeitos de Saturação (Waveshaping): Overdrive (Soft Clipping) e Fuzz (Hard Clipping)

'''
    Efeitos de saturação são processos não-lineares: em vez de apenas alterar o volume,
    deformam o formato da onda da guitarra para gerar novos harmônicos no espectro.

    1. Overdrive (Soft Clipping - estilo valvulado):
       - Arredonda os picos suavemente com tangente hiperbólica (mantém a dinâmica da palhetada).
       - Fórmula: y[n] = tanh(ganho * x[n])

    2. Fuzz (Hard Clipping Assimétrico - estilo Big Muff):
       - Corta os picos de forma brusca (onda quase quadrada) com leve deslocamento (bias)
         para gerar harmônicos pares, e depois remove o nível DC gerado.
       - Fórmula: y[n] = (clip(fuzz * x[n] + bias, -corte, corte) - clip(bias, -corte, corte)) / corte

    3. Filtro Tone (usado no Overdrive e no Fuzz):
       - Filtro passa-baixas IIR de 1ª ordem para domar os agudos gerados pela saturação.
       - Fórmula: y[n] = alpha * x[n] + (1 - alpha) * y[n-1]
         onde alpha = 1 - exp(-2 * pi * freq_corte / fs)

    4. Bitcrusher (Quantização + Aliasing - som 8-bit):
       - Eixo vertical (Bits): reduz os degraus de amplitude, gerando ruído de quantização.
         Fórmula: q[n] = round(x[n] * L) / L,   onde L = 2^(bits - 1)
       - Eixo horizontal (Redução): subamostra sem filtro anti-aliasing (Sample & Hold),
         violando Nyquist de propósito para dobrar agudos de volta no espectro (Aliasing).
         Fórmula: y[n] = q[M * floor(n / M)],   onde M = fator de redução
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


class Bitcrusher(EfeitoBase):
    """Efeito Lo-Fi / 8-bit: redução de bits (quantização) e taxa de amostragem (aliasing)."""

    def __init__(self, taxa_amostragem=44100):
        super().__init__("Bitcrusher", "Saturação", taxa_amostragem)
        self.parametros = {
            "bits":    {"valor": 6.0, "min": 2.0, "max": 16.0, "passo": 1.0,  "unidade": "b"},
            "reducao": {"valor": 6.0, "min": 1.0, "max": 30.0, "passo": 1.0,  "unidade": "x"},
            "mix":     {"valor": 1.0, "min": 0.0, "max": 1.0,  "passo": 0.05, "unidade": "%"},
        }

    def processar(self, bloco):
        bits = self.parametros["bits"]["valor"]
        fator = int(self.parametros["reducao"]["valor"])
        mix = self.parametros["mix"]["valor"]

        # 1. Quantização (Bit Depth Reduction): reduz o número de degraus verticais da onda
        #    Formula: niveis = 2^(bits - 1)  ->  y = round(x * niveis) / niveis
        niveis = 2.0 ** (bits - 1.0)
        quantizado = np.round(bloco * niveis) / niveis

        # 2. Subamostragem sem anti-aliasing (Sample & Hold):
        #    Pega 1 amostra a cada 'fator' e repete ela congelada, gerando Aliasing (som 8-bit)
        if fator > 1:
            amostras_pegas = quantizado[::fator]
            esmagado = np.repeat(amostras_pegas, fator)[:len(bloco)]
        else:
            esmagado = quantizado

        # 3. Mix (Dry/Wet): permite misturar a guitarra limpa com o som robótico
        return (1.0 - mix) * bloco + (mix * esmagado)


# --- TESTE DIRETO NA PEDALEIRA ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito

    overdrive = Overdrive()
    overdrive.ativo = False
    fuzz = Fuzz()
    fuzz.ativo = False
    bitcrusher = Bitcrusher()

    testar_efeito([overdrive, fuzz, bitcrusher])