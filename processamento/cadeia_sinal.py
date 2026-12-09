# Controla ganho In/Out, ordem dos pedais e salva dados pros gráficos

import importlib
import inspect
import os
import sys
from datetime import datetime
import numpy as np

# volta um nível (de processamento/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from processamento.efeitos.efeito_base import EfeitoBase

# Ordem clássica da cadeia de sinal de guitarra para exibir no catálogo
ORDEM_CATEGORIAS = [
    "Dinâmica",
    "Filtro",
    "Saturação",
    "Modulação",
    "Tempo",
    "Espaço",
    "Neural/IR",
    "Utilitário",
]


class CadeiaSinal:
    """Controla ganho In/Out, ordem dos pedais, VU meters e captura de dados para gráficos."""

    def __init__(self, efeitos=None, taxa_amostragem=44100, segundos_historico=2.0):
        self.taxa_amostragem = taxa_amostragem
        self.efeitos = list(efeitos) if efeitos else []

        # Controle de ganho de entrada e saída em dB
        self.ganho_entrada_db = 0.0
        self.ganho_saida_db = 0.0
        self.mudo = False  # usado para afinar em silêncio

        # Medidores de nível (VU) em dBFS e indicadores de clipping
        self.nivel_in_db = -60.0
        self.nivel_out_db = -60.0
        self.clipping_in = False
        self.clipping_out = False

        # Buffers circulares para alimentar o afinador (dry) e salvar dados dos gráficos (dry/wet)
        self._tam_hist = max(8192, int(taxa_amostragem * segundos_historico))
        self._buf_dry = np.zeros(self._tam_hist, dtype=np.float32)
        self._buf_wet = np.zeros(self._tam_hist, dtype=np.float32)
        self._pos_hist = 0

    def _gravar_historico(self, dry, wet):
        """Grava o bloco atual nos buffers circulares de entrada (dry) e saída (wet)."""
        n = len(dry)
        if n >= self._tam_hist:
            self._buf_dry[:] = dry[-self._tam_hist:]
            self._buf_wet[:] = wet[-self._tam_hist:]
            self._pos_hist = 0
            return

        fim = self._pos_hist + n
        if fim <= self._tam_hist:
            self._buf_dry[self._pos_hist:fim] = dry
            self._buf_wet[self._pos_hist:fim] = wet
        else:
            parte1 = self._tam_hist - self._pos_hist
            self._buf_dry[self._pos_hist:] = dry[:parte1]
            self._buf_wet[self._pos_hist:] = wet[:parte1]
            self._buf_dry[:n - parte1] = dry[parte1:]
            self._buf_wet[:n - parte1] = wet[parte1:]

        self._pos_hist = fim % self._tam_hist

    def obter_ultimas_amostras(self, quantidade, origem="dry"):
        """Retorna as últimas N amostras contínuas do buffer circular ('dry' ou 'wet')."""
        buf = self._buf_dry if origem == "dry" else self._buf_wet
        n = min(quantidade, self._tam_hist)
        pos = self._pos_hist
        if pos >= n:
            return buf[pos - n:pos].copy()
        falta = n - pos
        return np.concatenate((buf[self._tam_hist - falta:], buf[:pos]))

    def processar(self, bloco):
        """Processa um bloco de áudio completo pela cadeia em tempo real."""
        # 1. Ganho de entrada (dB -> ganho linear)
        ganho_in = 10.0 ** (self.ganho_entrada_db / 20.0)
        sinal_dry = (bloco * ganho_in).astype(np.float32)

        pico_in = float(np.max(np.abs(sinal_dry))) if len(sinal_dry) else 0.0
        self.nivel_in_db = 20.0 * np.log10(max(pico_in, 1e-6))
        self.clipping_in = pico_in >= 0.99

        # 2. Snapshot da lista atual (evita conflito quando o editor altera pedais durante o áudio)
        cadeia_atual = self.efeitos

        if self.mudo:
            sinal_wet = np.zeros_like(sinal_dry)
            self.nivel_out_db = -60.0
            self.clipping_out = False
        else:
            sinal = sinal_dry
            for pedal in cadeia_atual:
                sinal = pedal.executar(sinal)

            # 3. Ganho de saída (dB -> ganho linear) e proteção contra clipping
            ganho_out = 10.0 ** (self.ganho_saida_db / 20.0)
            sinal = (sinal * ganho_out).astype(np.float32)

            pico_out = float(np.max(np.abs(sinal))) if len(sinal) else 0.0
            self.nivel_out_db = 20.0 * np.log10(max(pico_out, 1e-6))
            self.clipping_out = pico_out >= 0.99

            sinal_wet = np.clip(sinal, -1.0, 1.0)

        # 4. Salva nos buffers circulares (dry sempre gravado para o afinador funcionar no mudo)
        self._gravar_historico(sinal_dry, sinal_wet)
        return sinal_wet

    # --- Controle da ordem e edição dos pedais (troca atômica de lista) ---
    def adicionar_efeito(self, efeito, indice=None):
        nova_lista = list(self.efeitos)
        if indice is None or indice >= len(nova_lista):
            nova_lista.append(efeito)
        else:
            nova_lista.insert(max(0, indice), efeito)
        self.efeitos = nova_lista

    def substituir_efeito(self, indice, novo_efeito):
        if 0 <= indice < len(self.efeitos):
            nova_lista = list(self.efeitos)
            nova_lista[indice] = novo_efeito
            self.efeitos = nova_lista

    def remover_efeito(self, indice):
        if 0 <= indice < len(self.efeitos):
            nova_lista = list(self.efeitos)
            nova_lista.pop(indice)
            self.efeitos = nova_lista

    def mover_efeito(self, indice, direcao):
        """Move um pedal na cadeia (-1 para mais perto da entrada, +1 para mais perto da saída)."""
        novo_idx = indice + direcao
        if 0 <= indice < len(self.efeitos) and 0 <= novo_idx < len(self.efeitos):
            nova_lista = list(self.efeitos)
            nova_lista[indice], nova_lista[novo_idx] = nova_lista[novo_idx], nova_lista[indice]
            self.efeitos = nova_lista
            return novo_idx
        return indice

    def ajustar_ganho_entrada(self, delta_db):
        self.ganho_entrada_db = round(float(np.clip(self.ganho_entrada_db + delta_db, -24.0, 24.0)), 1)

    def ajustar_ganho_saida(self, delta_db):
        self.ganho_saida_db = round(float(np.clip(self.ganho_saida_db + delta_db, -24.0, 24.0)), 1)

    def salvar_dados_graficos(self, pasta_destino=None):
        """Exporta os últimos segundos (dry e wet) em .npz para gerar gráficos de tempo e FFT."""
        if pasta_destino is None:
            raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
            pasta_destino = os.path.join(raiz, "dados_graficos")
        os.makedirs(pasta_destino, exist_ok=True)

        dry = self.obter_ultimas_amostras(self._tam_hist, origem="dry")
        wet = self.obter_ultimas_amostras(self._tam_hist, origem="wet")
        nomes = [f"{p.nome} ({'ON' if p.ativo else 'OFF'})" for p in self.efeitos]

        carimbo = datetime.now().strftime("%Y%m%d_%H%M%S")
        caminho = os.path.join(pasta_destino, f"captura_{carimbo}.npz")
        np.savez(
            caminho,
            dry=dry,
            wet=wet,
            taxa_amostragem=self.taxa_amostragem,
            ganho_entrada_db=self.ganho_entrada_db,
            ganho_saida_db=self.ganho_saida_db,
            efeitos=np.array(nomes, dtype=object),
        )
        return caminho


def descobrir_catalogo_efeitos(taxa_amostragem=44100):
    """Varre processamento/efeitos/ e os IRs .wav para montar o catálogo separado por categorias."""
    catalogo = {}
    pasta_efeitos = os.path.join(os.path.dirname(__file__), "efeitos")
    pasta_raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    pasta_irs = os.path.join(pasta_raiz, "recursos_arq_ext", "respostas_impulso")

    def registrar(categoria, nome, fabrica):
        catalogo.setdefault(categoria, [])
        if not any(item["nome"] == nome for item in catalogo[categoria]):
            catalogo[categoria].append({
                "nome": nome,
                "categoria": categoria,
                "criar": fabrica,
            })

    # 1. Descobre automaticamente todas as classes de pedais em processamento/efeitos/
    # Ignora base, gabinete (carregado via .wav abaixo) e neural (deixado para depois)
    ignorar = {"__init__.py", "efeito_base.py", "gabinete.py", "neural.py"}
    if os.path.isdir(pasta_efeitos):
        for arq in sorted(os.listdir(pasta_efeitos)):
            if not arq.endswith(".py") or arq in ignorar:
                continue

            nome_modulo = f"processamento.efeitos.{arq[:-3]}"
            try:
                modulo = importlib.import_module(nome_modulo)
            except Exception:
                continue

            for _, cls in inspect.getmembers(modulo, inspect.isclass):
                if cls is EfeitoBase or not issubclass(cls, EfeitoBase):
                    continue
                if cls.__module__ != nome_modulo:
                    continue

                # Só registra classes que podem ser instanciadas sem argumentos obrigatórios extras
                sig = inspect.signature(cls.__init__)
                obrigatorios = [
                    p for nome_p, p in sig.parameters.items()
                    if nome_p != "self"
                    and p.default is inspect.Parameter.empty
                    and p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                ]
                if obrigatorios:
                    continue

                aceita_fs = "taxa_amostragem" in sig.parameters
                fabrica = (
                    (lambda fs=taxa_amostragem, c=cls: c(taxa_amostragem=fs))
                    if aceita_fs else
                    (lambda fs=taxa_amostragem, c=cls: c())
                )
                try:
                    exemplo = fabrica(taxa_amostragem)
                    registrar(exemplo.categoria, exemplo.nome, fabrica)
                except Exception:
                    continue

    # 2. Carrega todos os arquivos .wav de gabinete (IR)
    try:
        from processamento.efeitos.gabinete import SimuladorGabinete
        if os.path.isdir(pasta_irs):
            for raiz, _, arquivos in os.walk(pasta_irs):
                for arq in sorted(arquivos):
                    if arq.lower().endswith(".wav"):
                        caminho = os.path.join(raiz, arq)
                        nome_ir = os.path.splitext(arq)[0]
                        fabrica = lambda fs=taxa_amostragem, p=caminho: SimuladorGabinete(p, taxa_amostragem=fs)
                        registrar("Neural/IR", f"IR: {nome_ir[:18]}", fabrica)
    except Exception:
        pass

    # 3. Ordena as categorias na ordem da cadeia de sinal
    catalogo_ordenado = {}
    for cat in ORDEM_CATEGORIAS:
        if cat in catalogo:
            catalogo_ordenado[cat] = sorted(catalogo[cat], key=lambda x: x["nome"].lower())
    for cat in sorted(catalogo.keys()):
        if cat not in catalogo_ordenado:
            catalogo_ordenado[cat] = sorted(catalogo[cat], key=lambda x: x["nome"].lower())

    return catalogo_ordenado


# --- TESTE DIRETO DA CADEIA COMPLETA NA BANCADA ---
if __name__ == "__main__":
    from processamento.bancada_efeito import testar_efeito

    taxa = 44100
    catalogo = descobrir_catalogo_efeitos(taxa)

    # Monta uma cadeia inicial básica (1 pedal de cada categoria principal disponível)
    pedais_iniciais = []
    for cat in ("Dinâmica", "Saturação", "Tempo", "Espaço", "Neural/IR"):
        if cat in catalogo and catalogo[cat]:
            pedal = catalogo[cat][0]["criar"](taxa)
            pedal.ativo = cat in ("Saturação", "Neural/IR")
            pedais_iniciais.append(pedal)

    cadeia = CadeiaSinal(pedais_iniciais, taxa_amostragem=taxa)
    testar_efeito(cadeia, taxa_amostragem=taxa)