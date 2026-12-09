import numpy as np
from threading import Lock
from time import perf_counter
from interface.gravacao import Gravacao
from pathlib import Path
from audio import motor_audio
from processamento.afinador import Afinador
from processamento.cadeia_sinal import CadeiaSinal, descobrir_catalogo_efeitos
from processamento.efeitos.gabinete import SimuladorGabinete

TAMANHO_BUFFER = 512
CANAIS = 2


def catalogo_efeitos():
    catalogo = descobrir_catalogo_efeitos()
    pasta = Path(__file__).resolve().parents[1] / 'recursos_arq_ext' / 'respostas_impulso'
    for item in catalogo:
        if item['modulo'] == 'gabinete':
            for arquivo in pasta.rglob('*.wav'):
                if item['nome'] == f'Gabinete ({arquivo.stem})':
                    item['ir'] = str(arquivo)
                    break
    return catalogo


def criar_efeito(item, taxa):
    # Alguns efeitos criam buffers e filtros no construtor, então só trocar a taxa não basta.
    if 'ir' in item:
        return SimuladorGabinete(item['ir'], taxa_amostragem=taxa)
    efeito = item['criar']()
    if efeito.taxa_amostragem != taxa:
        efeito = type(efeito)(taxa_amostragem=taxa)
    return efeito


def juntar_blocos(blocos):
    if not blocos:
        return np.array([]), np.array([])
    entrada = np.concatenate([bloco[0] for bloco in blocos])
    saida = np.concatenate([bloco[1] for bloco in blocos])
    return entrada, saida


class PedalMonitorado:
    # A cadeia chama executar normalmente. Só guardamos as amostras para o gráfico.
    def __init__(self, item, taxa, buffer=TAMANHO_BUFFER):
        self.item = item
        self.efeito = criar_efeito(item, taxa)
        self.monitorar = False
        self.mini = False
        self.max_blocos = max(1, (4096 + buffer - 1) // buffer)
        self.blocos = ()

    def executar(self, sinal):
        if self.monitorar or self.mini:
            entrada = sinal.copy()
        saida = self.efeito.executar(sinal)
        if self.monitorar or self.mini:
            self.blocos = (self.blocos + ((entrada, saida.copy()),))[-self.max_blocos:]
        return saida

    def resetar(self):
        self.efeito.resetar()
        self.blocos = ()


class PonteAudio:
    def __init__(self, canal, taxa, buffer=TAMANHO_BUFFER):
        self.canal = canal
        self.buffer = buffer
        self.max_blocos = max(1, (4096 + buffer - 1) // buffer)
        self.bypass = False
        self.mini = False
        self.picos = (0.0, 0.0)
        self.clipping = (False, False)
        self.ultimo_clip = (0.0, 0.0)
        self.tempo_bloco = 0.0
        self.falhas = 0
        self.blocos_perdidos = 0
        self.gravacao = None
        self.trava_gravacao = Lock()
        self.taxa = taxa
        self.cadeia = CadeiaSinal()
        self.afinador = Afinador(taxa_amostragem=taxa)
        self.ganho_in = 0.0
        self.ganho_out = 0.0
        self.modo_afinador = False
        self.mudo = True
        self.blocos = ()
        self.trava = Lock()
        self.erro = ''
        self.aviso = ''
        self.stream = None

    def callback(self, indata, outdata, frames, time_info, status):
        inicio = perf_counter()
        try:
            if status:
                self.aviso = str(status)
                self.falhas += 1

            entrada = indata[:, self.canal].copy()
            saida = np.zeros_like(entrada)
            pico_saida = 0.0

            if not self.trava.acquire(blocking=False):
                self.blocos_perdidos += 1
            else:
                try:
                    if self.modo_afinador:
                        if not self.mudo:
                            saida = entrada.copy()
                    else:
                        sinal = entrada * (10 ** (self.ganho_in / 20))
                        if self.bypass:
                            saida = sinal
                        else:
                            saida = self.cadeia.processar(sinal)

                    saida = saida * (10 ** (self.ganho_out / 20))
                    pico_saida = float(np.max(np.abs(saida)))
                    if not np.all(np.isfinite(saida)):
                        raise ValueError('O processamento gerou amostras inválidas.')
                    saida = np.clip(saida, -1.0, 1.0).astype(np.float32)
                finally:
                    self.trava.release()

            outdata[:] = saida[:, None]
            pico_in = float(np.max(np.abs(entrada)))
            self.picos = (pico_in, pico_saida)
            self.clipping = (pico_in >= 1.0, pico_saida >= 1.0)

            agora = perf_counter()
            clip_in, clip_out = self.ultimo_clip
            if self.clipping[0]:
                clip_in = agora
            if self.clipping[1]:
                clip_out = agora
            self.ultimo_clip = (clip_in, clip_out)

            self.blocos = (self.blocos + ((entrada, saida),))[-self.max_blocos:]

            # Evita bloquear o callback de áudio esperando a trava de gravação
            if self.gravacao is not None and self.trava_gravacao.acquire(blocking=False):
                try:
                    if self.gravacao is not None:
                        self.gravacao.adicionar(entrada, saida)
                finally:
                    self.trava_gravacao.release()

            self.tempo_bloco = (perf_counter() - inicio) * 1000
        except Exception as erro:
            outdata.fill(0)
            self.erro = f'{type(erro).__name__}: {erro}'
            raise motor_audio.sd.CallbackAbort from erro

    def iniciar_gravacao(self):
        gravacao = Gravacao(self.taxa)
        with self.trava_gravacao:
            self.gravacao = gravacao

    def parar_gravacao(self):
        with self.trava_gravacao:
            gravacao = self.gravacao
            self.gravacao = None
        return gravacao

    def mudar_mini(self, ativo):
        self.mini = ativo
        with self.trava:
            for pedal in self.cadeia:
                pedal.mini = ativo
                pedal.blocos = ()

    def mudar_bypass(self, ativo):
        with self.trava:
            self.bypass = ativo
            for pedal in self.cadeia:
                pedal.blocos = ()

    def atualizar_afinacao(self):
        # O afinador é atualizado pelo timer, não pela thread de áudio.
        entrada, _ = juntar_blocos(self.blocos)
        if len(entrada) < self.afinador.tamanho_janela:
            return None
        self.afinador.processar_audio(entrada)
        return self.afinador.obter_frequencia()

    def escolher_monitor(self, indice):
        with self.trava:
            for i, pedal in enumerate(self.cadeia):
                pedal.monitorar = i == indice
                pedal.mini = self.mini
                pedal.blocos = ()

    def mudar_modo(self, afinador):
        with self.trava:
            self.modo_afinador = afinador
            self.blocos = ()
            for pedal in self.cadeia:
                pedal.blocos = ()
        self.afinador.resetar()

    def copiar_configuracao(self, anterior):
        # Ao trocar de dispositivo, recria os pedais na nova taxa mantendo os valores.
        self.ganho_in = anterior.ganho_in
        self.ganho_out = anterior.ganho_out
        self.mudo = anterior.mudo
        self.bypass = anterior.bypass
        self.mini = anterior.mini
        self.modo_afinador = anterior.modo_afinador
        for antigo in anterior.cadeia:
            pedal = PedalMonitorado(antigo.item, self.taxa, self.buffer)
            pedal.efeito.ativo = antigo.efeito.ativo
            for chave, dados in antigo.efeito.parametros.items():
                pedal.efeito.definir_parametro(chave, dados['valor'])
            self.cadeia.adicionar(pedal)

    def start(self):
        self.stream.start()

    def stop(self):
        self.stream.stop()

    def close(self):
        self.stream.close()

    @property
    def active(self):
        return self.stream.active

    @property
    def latency(self):
        return self.stream.latency

    @property
    def samplerate(self):
        return self.stream.samplerate


def abrir_stream(id_entrada, id_saida, canal, taxa=44100, api='Windows WDM-KS', buffer=TAMANHO_BUFFER, anterior=None):
    n_entrada = min(CANAIS, motor_audio.sd.query_devices(id_entrada)['max_input_channels'])
    n_saida = min(CANAIS, motor_audio.sd.query_devices(id_saida)['max_output_channels'])
    if not 0 <= canal < n_entrada or n_saida < 1:
        raise ValueError('Canal de áudio inválido.')

    latencia = max(0.015, buffer / taxa * 1.5)
    if api == 'Windows WASAPI':
        n_entrada = canal + 1
        latencia = 'low'

    ponte = PonteAudio(canal, taxa, buffer)
    ponte.stream = motor_audio.sd.Stream(device=(id_entrada, id_saida),
                                        samplerate=taxa, blocksize=buffer,
                                        channels=(n_entrada, n_saida),
                                        callback=ponte.callback, latency=latencia)
    try:
        ponte.taxa = int(round(ponte.samplerate))
        ponte.afinador = Afinador(taxa_amostragem=ponte.taxa)
        if anterior is not None:
            ponte.copiar_configuracao(anterior)
    except Exception:
        ponte.close()
        raise
    return ponte
