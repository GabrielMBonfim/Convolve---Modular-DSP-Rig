# Efeitos Neurais: Carregador de Modelos NAM (Neural Amp Modeler - WaveNet / LSTM)

# NOTA FUTURA — Modelos NAM (Neural Amp Modeler):
# Ainda não entrou na descoberta automática porque o `import nam` (ou a integração
# direta do modelo neural para amp/captura) ainda não deu certo / ficou pendente de
# ajuste e testes no ambiente.
# Ideia para testar depois: em vez de depender só de `import nam`, avaliar usar a
# biblioteca `pedalboard` (da Spotify) para rodar os modelos/processamento de forma
# mais estável e direta no fluxo de áudio, e então plugar a classe em EfeitoBase.


'''
    O Neural Amp Modeler (NAM) utiliza redes neurais não-lineares (WaveNet com
    convoluções causais dilatadas ou LSTM recorrente) para modelar o comportamento
    dinâmico de pedais, pré-amplificadores e amplificadores valvulados reais.

    Conceitos de PDS aplicados:
    1. Continuidade de Campo Receptivo (Receptive Field):
       - Redes WaveNet precisam de R amostras passadas para calcular a saída atual.
       - Mantemos um buffer de histórico de (R - 1) amostras entre blocos
         para evitar descontinuidades e ruídos na taxa do blocksize.

    2. Flush-to-Zero (Denormals) e Taxa Nativa (48 kHz):
       - Evita queda brusca de desempenho da CPU quando ativações decaem perto de zero.
       - Operando em 48 kHz (taxa nativa do Tone 3000), evita reamostragem em tempo real.
'''
'''
import json
import os
import sys
import time
from math import gcd
import numpy as np
from scipy.signal import resample_poly
import torch
from nam.models import init_from_nam

# Evita troca excessiva de threads e lentidão por números denormais na CPU
torch.set_num_threads(1)
torch.set_flush_denormal(True)

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from processamento.efeitos.efeito_base import EfeitoBase


class _ContadorPesos(list):
    """Lista auxiliar que mede quantos floats a importação de um sub-modelo NAM consome."""

    def __init__(self, capacidade=5_000_000):
        super().__init__()
        self._capacidade = capacidade
        self.lidos = 0

    def __len__(self):
        return self._capacidade

    def __getitem__(self, idx):
        if isinstance(idx, slice):
            fim = idx.stop if idx.stop is not None else 0
            if fim > self.lidos:
                self.lidos = fim
            return [0.0] * max(0, fim - (idx.start or 0))
        if isinstance(idx, int) and (idx + 1) > self.lidos:
            self.lidos = idx + 1
        return 0.0

    def __iter__(self):
        for i in range(self._capacidade):
            self.lidos = i + 1
            yield 0.0


class PedalNAM(EfeitoBase):
    """Carregador de arquivos .nam (pedais, amps e amp+cab) em tempo real."""

    def __init__(self, caminho_nam, categoria="Neural/IR", taxa_amostragem=48000):
        nome_arquivo = os.path.splitext(os.path.basename(caminho_nam))[0]
        super().__init__(f"NAM: {nome_arquivo[:14]}", categoria, taxa_amostragem)

        self.parametros = {
            "input": {"valor": 0.0, "min": -12.0, "max": 12.0, "passo": 1.0,  "unidade": "dB"},
            "level": {"valor": 1.0, "min": 0.0,   "max": 2.0,  "passo": 0.05, "unidade": "x"},
            "mix":   {"valor": 1.0, "min": 0.0,   "max": 1.0,  "passo": 0.05, "unidade": "%"},
        }

        if not os.path.exists(caminho_nam):
            raise FileNotFoundError(f"Arquivo .nam não encontrado: {caminho_nam}")

        with open(caminho_nam, "r", encoding="utf-8") as f:
            config = json.load(f)

        self._fs_modelo = int(config.get("sample_rate", 48000))
        self._modelo = self._inicializar_modelo(config)
        self._modelo.eval()

        # Campo receptivo da rede neural (quantas amostras passadas ela enxerga)
        rf = getattr(self._modelo, "receptive_field", None)
        if rf is None and hasattr(self._modelo, "model"):
            rf = getattr(self._modelo.model, "receptive_field", 1)
        self._receptive_field = int(rf or 1)
        self._tam_historico = max(0, self._receptive_field - 1)
        self._historico = np.zeros(self._tam_historico, dtype=np.float32)

    def _montar_config_submodelo(self, item, config_pai):
        """Normaliza um item interno do SlimmableContainer para o padrão do init_from_nam."""
        if not isinstance(item, dict):
            raise ValueError(f"Sub-modelo inválido no container: {type(item).__name__}")

        if "model" in item and isinstance(item["model"], dict):
            item = item["model"]

        if "architecture" in item and "config" in item:
            cfg = dict(item)
        elif "layers_configs" in item:
            cfg = {"architecture": "WaveNet", "config": dict(item)}
        elif "hidden_size" in item or "num_layers" in item:
            cfg = {"architecture": "LSTM", "config": dict(item)}
        else:
            raise ValueError(f"Sub-modelo sem arquitetura conhecida (chaves: {list(item.keys())})")

        cfg.setdefault("version", config_pai.get("version", "0.5.4"))
        cfg.setdefault("sample_rate", config_pai.get("sample_rate", 48000))
        return cfg

    def _inicializar_modelo(self, config):
        """Carrega o modelo NAM (com suporte a SlimmableContainer do Tone 3000)."""
        arq = config.get("architecture")
        if arq != "SlimmableContainer":
            try:
                return init_from_nam(config)
            except KeyError as erro:
                raise ValueError(f"Arquitetura '{arq}' não suportada") from erro

        sub_cfg = config.get("config", {})
        pesos_totais = config.get("weights", [])

        # Caso 1: Lista de sub-modelos em 'models' ou 'submodels'
        for chave_lista in ("models", "submodels"):
            if isinstance(sub_cfg, dict) and sub_cfg.get(chave_lista):
                submodelos = [
                    self._montar_config_submodelo(item, config)
                    for item in sub_cfg[chave_lista]
                ]

                contagens = []
                for sm in submodelos:
                    teste = dict(sm)
                    contador = _ContadorPesos()
                    teste["weights"] = contador
                    init_from_nam(teste)
                    contagens.append(contador.lidos)

                # Escolhe o sub-modelo mais completo (maior número de parâmetros)
                idx_maior = max(range(len(contagens)), key=lambda i: contagens[i])
                alvo = dict(submodelos[idx_maior])

                if "weights" in alvo:
                    return init_from_nam(alvo)

                if sum(contagens) == len(pesos_totais):
                    inicio = sum(contagens[:idx_maior])
                    alvo["weights"] = pesos_totais[inicio:inicio + contagens[idx_maior]]
                elif contagens[idx_maior] == len(pesos_totais):
                    alvo["weights"] = pesos_totais
                else:
                    raise ValueError(
                        f"Divergência de pesos no SlimmableContainer "
                        f"(arquivo={len(pesos_totais)}, submodelos={contagens})"
                    )

                return init_from_nam(alvo)

        # Caso 2: Único sub-modelo em 'model'
        if isinstance(sub_cfg, dict) and isinstance(sub_cfg.get("model"), dict):
            alvo = self._montar_config_submodelo(sub_cfg["model"], config)
            alvo.setdefault("weights", pesos_totais)
            return init_from_nam(alvo)

        # Caso 3: WaveNet slimmable direta com 'layers_configs'
        if isinstance(sub_cfg, dict) and "layers_configs" in sub_cfg:
            camadas_norm = []
            for camada in sub_cfg["layers_configs"]:
                c = dict(camada)
                if isinstance(c.get("channels"), list):
                    c["channels"] = c["channels"][-1]
                if isinstance(c.get("head_size"), list):
                    c["head_size"] = c["head_size"][-1]
                camadas_norm.append(c)

            novo_cfg = {
                "version": config.get("version", "0.5.4"),
                "architecture": "WaveNet",
                "config": {
                    "layers_configs": camadas_norm,
                    "head_scale": sub_cfg.get("head_scale", 0.02),
                },
                "weights": pesos_totais,
                "sample_rate": config.get("sample_rate", 48000),
            }
            return init_from_nam(novo_cfg)

        chaves = list(sub_cfg.keys()) if isinstance(sub_cfg, dict) else type(sub_cfg).__name__
        raise ValueError(f"SlimmableContainer não reconhecido (chaves: {chaves})")

    def _inferir_rede(self, sinal_1d):
        """Executa a passagem forward na rede neural mantendo o contexto passado contínuo."""
        if self._tam_historico > 0:
            entrada_completa = np.concatenate((self._historico, sinal_1d))
            self._historico = entrada_completa[-self._tam_historico:].copy()
        else:
            entrada_completa = sinal_1d

        tensor_in = torch.from_numpy(entrada_completa).float()

        with torch.inference_mode():
            try:
                saida_tensor = self._modelo(tensor_in, pad_start=False)
            except TypeError:
                saida_tensor = self._modelo(tensor_in)

        saida_np = saida_tensor.detach().cpu().numpy().astype(np.float32)
        return saida_np[-len(sinal_1d):]

    def processar(self, bloco):
        input_db = self.parametros["input"]["valor"]
        level = self.parametros["level"]["valor"]
        mix = self.parametros["mix"]["valor"]
        num_amostras = len(bloco)

        # 1. Aplica o ganho de entrada (Input Trim em dB) para dosar a saturação
        ganho_in = 10.0 ** (input_db / 20.0)
        sinal_in = (bloco * ganho_in).astype(np.float32)

        # 2. Executa na taxa nativa (ideal) ou reamostra sem duplicar amostras no histórico
        if self._fs_modelo != self.taxa_amostragem:
            divisor = gcd(self._fs_modelo, self.taxa_amostragem)
            up = self._fs_modelo // divisor
            down = self.taxa_amostragem // divisor

            sinal_na_taxa_nam = resample_poly(sinal_in, up, down).astype(np.float32)
            processado_nam = self._inferir_rede(sinal_na_taxa_nam)
            volta = resample_poly(processado_nam, down, up).astype(np.float32)

            if len(volta) >= num_amostras:
                sinal_wet = volta[:num_amostras]
            else:
                sinal_wet = np.pad(volta, (0, num_amostras - len(volta)), mode="edge")
        else:
            sinal_wet = self._inferir_rede(sinal_in)

        # 3. Mix (Dry/Wet) e Level de saída
        saida = (1.0 - mix) * bloco + (mix * sinal_wet)
        return saida * level

    def resetar(self):
        if self._tam_historico > 0:
            self._historico.fill(0.0)


# --- TESTE DIRETO NA PEDALEIRA (Overdrive -> Fuzz -> 8 Modelos NAM em 48 kHz) ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito
    from processamento.efeitos.saturacao import Overdrive, Fuzz

    taxa = 48000  # Taxa nativa dos modelos NAM do Tone 3000
    pasta_raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
    pasta_nam = os.path.join(pasta_raiz, "recursos_arq_ext", "modelos_nam")

    os.makedirs(pasta_nam, exist_ok=True)

    arquivos_nam = []
    for raiz, _, arquivos in os.walk(pasta_nam):
        for arq in sorted(arquivos):
            if arq.lower().endswith(".nam"):
                arquivos_nam.append(os.path.join(raiz, arq))

    if not arquivos_nam:
        print(f"Nenhum arquivo .nam encontrado em:\n{pasta_nam}")
        sys.exit(1)

    overdrive = Overdrive(taxa_amostragem=taxa)
    overdrive.ativo = False
    fuzz = Fuzz(taxa_amostragem=taxa)
    fuzz.ativo = False

    modelos_nam = []
    avisos = []
    for caminho in arquivos_nam:
        if len(modelos_nam) >= 8:
            break
        try:
            pedal_nam = PedalNAM(caminho, taxa_amostragem=taxa)
            pedal_nam.ativo = (len(modelos_nam) == 0)
            modelos_nam.append(pedal_nam)
        except Exception as e:
            avisos.append(f" - {os.path.basename(caminho)}: {e}")

    if avisos:
        print("\n[Aviso] Alguns arquivos .nam foram ignorados:")
        print("\n".join(avisos))
        time.sleep(2.5)

    if not modelos_nam:
        print("Nenhum modelo .nam compatível pôde ser carregado.")
        sys.exit(1)

    testar_efeito([overdrive, fuzz] + modelos_nam, taxa_amostragem=taxa, tamanho_buffer=1024)
    
    '''