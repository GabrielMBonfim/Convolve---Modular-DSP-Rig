from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QTabWidget, QFrame, QMessageBox)
from audio import motor_audio
from interface.ponte_audio import abrir_stream, atualizar_afinacao
from interface.componentes.painel_afinador import PainelAfinador
from interface.componentes.grafico_sinal import GraficoSinal
from interface.configurar_audio import ConfigurarAudio


class JanelaPrincipal(QMainWindow):
    def __init__(self, stream, config):
        super().__init__()
        self.stream = stream
        self.config = config
        self.setWindowTitle('Convolve - Modular DSP Rig')
        self.resize(1050, 730)
        self.setMinimumSize(740, 560)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(22, 18, 22, 15)
        topo = QHBoxLayout()
        marca = QLabel('CONVOLVE<span style="color:#e2b96d;">.</span>')
        marca.setObjectName('brand')
        topo.addWidget(marca)
        subtitulo = QLabel('MODULAR DSP RIG')
        subtitulo.setObjectName('eyebrow')
        topo.addWidget(subtitulo)
        topo.addStretch()
        self.estado = QLabel('Áudio ativo')
        topo.addWidget(self.estado)
        configurar = QPushButton('Configurar áudio')
        configurar.clicked.connect(self.configurar_audio)
        topo.addWidget(configurar)
        self.botao_audio = QPushButton('Parar áudio')
        self.botao_audio.clicked.connect(self.alternar_audio)
        topo.addWidget(self.botao_audio)
        layout.addLayout(topo)

        self.abas = QTabWidget()
        layout.addWidget(self.abas, 1)

        pagina = QWidget()
        rack = QVBoxLayout(pagina)
        titulo = QLabel('Cadeia de sinal')
        titulo.setObjectName('sectionTitle')
        rack.addWidget(titulo)
        quadro = QFrame()
        quadro.setObjectName('pedal')
        linha = QHBoxLayout(quadro)
        linha.addWidget(QLabel('IN  →'))
        linha.addStretch()
        aviso = QLabel('Efeitos serão adicionados na próxima etapa')
        aviso.setObjectName('muted')
        aviso.setWordWrap(True)
        linha.addWidget(aviso)
        linha.addStretch()
        linha.addWidget(QLabel('→  OUT'))
        quadro.setMinimumHeight(100)
        rack.addWidget(quadro)
        rack.addWidget(QLabel('Monitor de sinal (áudio direto)'))
        self.grafico = GraficoSinal()
        rack.addWidget(self.grafico, 1)
        self.abas.addTab(pagina, 'Pedaleira')

        self.afinador = PainelAfinador()
        self.abas.addTab(self.afinador, 'Afinador')
        self.latencia = QLabel()
        self.latencia.setObjectName('muted')
        layout.addWidget(self.latencia)
        self.atualizar_estado()

        # O afinador e os gráficos ficam fora do callback de áudio.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.atualizar_tela)
        self.timer.start(50)

    def atualizar_tela(self):
        if self.stream is None:
            return
        if not self.stream.active:
            self.parar_audio()
            self.statusBar().showMessage('O stream foi interrompido. Confira os dispositivos.')
            return
        frequencia = atualizar_afinacao()
        self.afinador.atualizar(frequencia)
        if self.abas.currentIndex() == 0:
            sinal = motor_audio.buffer_afinador.copy()
            # Entrada e saída são iguais enquanto não há efeitos.
            self.grafico.atualizar(sinal, sinal, motor_audio.taxa_amostragem)

    def atualizar_estado(self):
        if self.stream is None:
            self.estado.setText('Áudio parado')
            self.botao_audio.setText('Iniciar áudio')
            self.latencia.setText('Latência estimada: —')
        else:
            self.estado.setText('Áudio ativo')
            self.botao_audio.setText('Parar áudio')
            entrada, saida = self.stream.latency
            self.latencia.setText(f'{self.config[4]} | {self.stream.samplerate:.0f} Hz | '
                                  f'Entrada: {entrada*1000:.2f} ms | '
                                  f'Saída: {saida*1000:.2f} ms | Total estimado: {(entrada+saida)*1000:.2f} ms')

    def parar_audio(self):
        if self.stream is not None:
            stream = self.stream
            self.stream = None
            try:
                stream.stop()
            except Exception as erro:
                self.statusBar().showMessage(str(erro))
            finally:
                try:
                    stream.close()
                except Exception as erro:
                    self.statusBar().showMessage(str(erro))
        self.afinador.limpar()
        self.grafico.limpar()
        self.atualizar_estado()

    def alternar_audio(self):
        if self.stream is not None:
            self.parar_audio()
        else:
            stream = None
            try:
                stream = abrir_stream(*self.config)
                stream.start()
                self.stream = stream
                self.atualizar_estado()
            except Exception as erro:
                if stream is not None:
                    stream.close()
                QMessageBox.warning(self, 'Erro de áudio', str(erro))

    def configurar_audio(self):
        self.parar_audio()
        dialogo = ConfigurarAudio()
        if dialogo.exec():
            self.stream = dialogo.stream
            self.config = dialogo.config
            self.atualizar_estado()

    def closeEvent(self, evento):
        self.timer.stop()
        self.parar_audio()
        evento.accept()
