from pathlib import Path
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QTabWidget, QMessageBox,
                               QScrollArea, QComboBox, QSlider, QCheckBox, QFileDialog)
from interface.ponte_audio import abrir_stream, catalogo_efeitos, PedalMonitorado, juntar_blocos
from interface.componentes.painel_afinador import PainelAfinador
from interface.componentes.grafico_sinal import GraficoSinal
from interface.componentes.cartao_pedal import CartaoPedal
from interface.configurar_audio import ConfigurarAudio


class JanelaPrincipal(QMainWindow):
    def __init__(self, stream, config):
        super().__init__()
        self.stream = stream
        self.ponte = stream
        self.config = config
        self.catalogo = catalogo_efeitos()
        self.setWindowTitle('Convolve - Modular DSP Rig')
        self.resize(1150, 850)
        self.setMinimumSize(740, 720)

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
        self.montar_pedaleira()

        pagina_afinador = QWidget()
        caixa = QVBoxLayout(pagina_afinador)
        self.afinador = PainelAfinador()
        caixa.addWidget(self.afinador, 1)
        self.mudo = QCheckBox('Silenciar a saída enquanto afino')
        self.mudo.setChecked(self.ponte.mudo)
        self.mudo.toggled.connect(self.alterar_mudo)
        caixa.addWidget(self.mudo, 0, Qt.AlignmentFlag.AlignHCenter)
        self.abas.addTab(pagina_afinador, 'Afinador')
        self.abas.currentChanged.connect(self.trocar_aba)
        self.latencia = QLabel()
        self.latencia.setObjectName('muted')
        layout.addWidget(self.latencia)
        self.atualizar_pedais()
        self.atualizar_estado()

        # O afinador e os gráficos ficam fora do callback de áudio.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.atualizar_tela)
        self.timer.start(50)

    def montar_pedaleira(self):
        pagina = QWidget()
        rack = QVBoxLayout(pagina)
        titulo = QLabel('Cadeia de sinal')
        titulo.setObjectName('sectionTitle')
        rack.addWidget(titulo)

        menu = QHBoxLayout()
        self.lista_efeitos = QComboBox()
        for item in self.catalogo:
            self.lista_efeitos.addItem(f"{item['categoria']} | {item['nome']}")
        menu.addWidget(self.lista_efeitos, 1)
        adicionar = QPushButton('+ Adicionar pedal')
        adicionar.setObjectName('primary')
        adicionar.clicked.connect(self.adicionar_pedal)
        menu.addWidget(adicionar)
        arquivo = QPushButton('Carregar IR (.wav)')
        arquivo.clicked.connect(self.carregar_ir)
        menu.addWidget(arquivo)
        rack.addLayout(menu)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setMinimumHeight(290)
        self.conteudo = QWidget()
        self.linha_pedais = QHBoxLayout(self.conteudo)
        self.linha_pedais.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.area.setWidget(self.conteudo)
        rack.addWidget(self.area, 2)

        ganhos = QHBoxLayout()
        self.ganho_in, self.valor_in = self.criar_ganho(ganhos, 'Ganho IN', self.ponte.ganho_in)
        self.ganho_out, self.valor_out = self.criar_ganho(ganhos, 'Ganho OUT', self.ponte.ganho_out)
        self.ganho_in.valueChanged.connect(self.alterar_ganho_in)
        self.ganho_out.valueChanged.connect(self.alterar_ganho_out)
        rack.addLayout(ganhos)

        linha = QHBoxLayout()
        linha.addWidget(QLabel('Monitor de sinal:'))
        self.monitor = QComboBox()
        self.monitor.currentIndexChanged.connect(self.trocar_monitor)
        linha.addWidget(self.monitor, 1)
        rack.addLayout(linha)
        self.grafico = GraficoSinal()
        rack.addWidget(self.grafico, 3)
        self.abas.addTab(pagina, 'Pedaleira')

    def criar_ganho(self, layout, nome, valor):
        layout.addWidget(QLabel(nome))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-30, 12)
        slider.setValue(int(valor))
        layout.addWidget(slider, 1)
        texto = QLabel(f'{valor:+g} dB')
        texto.setMinimumWidth(56)
        layout.addWidget(texto)
        return slider, texto

    def alterar_ganho_in(self, valor):
        self.ponte.ganho_in = valor
        self.valor_in.setText(f'{valor:+g} dB')

    def alterar_ganho_out(self, valor):
        self.ponte.ganho_out = valor
        self.valor_out.setText(f'{valor:+g} dB')

    def atualizar_pedais(self):
        while self.linha_pedais.count():
            item = self.linha_pedais.takeAt(0)
            if item.widget() is not None:
                item.widget().hide()
                item.widget().deleteLater()

        self.linha_pedais.addWidget(QLabel('IN →'))
        total = len(self.ponte.cadeia)
        if total == 0:
            aviso = QLabel('Escolha um efeito e clique em Adicionar pedal.')
            aviso.setObjectName('muted')
            self.linha_pedais.addWidget(aviso)
        for i, pedal in enumerate(self.ponte.cadeia):
            cartao = CartaoPedal(i, pedal, total)
            cartao.parametro.connect(self.alterar_parametro)
            cartao.ativar.connect(self.alternar_pedal)
            cartao.mover.connect(self.mover_pedal)
            cartao.remover.connect(self.remover_pedal)
            cartao.substituir.connect(self.substituir_pedal)
            cartao.inserir.connect(self.inserir_pedal)
            self.linha_pedais.addWidget(cartao)
            if i < total - 1:
                self.linha_pedais.addWidget(QLabel('→'))
        self.linha_pedais.addWidget(QLabel('→ OUT'))
        self.linha_pedais.addStretch()
        self.monitor.blockSignals(True)
        self.monitor.clear()
        self.monitor.addItem('Cadeia completa (IN / OUT)', -1)
        for i, pedal in enumerate(self.ponte.cadeia):
            self.monitor.addItem(f"{i + 1}. {pedal.item['nome']}", i)
        self.monitor.blockSignals(False)
        self.trocar_monitor()

    def criar_pedal(self, item=None):
        if item is None:
            indice = self.lista_efeitos.currentIndex()
            if indice < 0:
                return None
            item = self.catalogo[indice]
        try:
            return PedalMonitorado(item, self.ponte.taxa)
        except Exception as erro:
            QMessageBox.warning(self, 'Erro ao carregar pedal', str(erro))
            return None

    def adicionar_pedal(self):
        pedal = self.criar_pedal()
        if pedal is not None:
            with self.ponte.trava:
                self.ponte.cadeia.adicionar(pedal)
            self.atualizar_pedais()
            self.area.horizontalScrollBar().setValue(self.area.horizontalScrollBar().maximum())

    def inserir_pedal(self, indice):
        pedal = self.criar_pedal()
        if pedal is not None:
            with self.ponte.trava:
                self.ponte.cadeia.inserir(indice, pedal)
            self.atualizar_pedais()

    def substituir_pedal(self, indice):
        pedal = self.criar_pedal()
        if pedal is not None:
            with self.ponte.trava:
                self.ponte.cadeia.substituir(indice, pedal)
            self.atualizar_pedais()

    def mover_pedal(self, indice, direcao):
        with self.ponte.trava:
            self.ponte.cadeia.mover(indice, direcao)
        self.atualizar_pedais()

    def remover_pedal(self, indice):
        with self.ponte.trava:
            self.ponte.cadeia.remover(indice)
        self.atualizar_pedais()

    def alternar_pedal(self, indice, ativo):
        with self.ponte.trava:
            self.ponte.cadeia[indice].efeito.ativo = ativo

    def alterar_parametro(self, indice, chave, valor):
        with self.ponte.trava:
            self.ponte.cadeia[indice].efeito.definir_parametro(chave, valor)

    def carregar_ir(self):
        caminho, _ = QFileDialog.getOpenFileName(self, 'Escolher resposta ao impulso', '', 'Áudio WAV (*.wav)')
        if not caminho:
            return
        item = {'nome': f'Gabinete ({Path(caminho).stem})', 'categoria': 'Neural/IR',
                'modulo': 'gabinete', 'ir': caminho}
        pedal = self.criar_pedal(item)
        if pedal is not None:
            with self.ponte.trava:
                self.ponte.cadeia.adicionar(pedal)
            self.atualizar_pedais()

    def trocar_monitor(self, indice=None):
        monitor = self.monitor.currentData()
        if monitor is None:
            monitor = -1
        self.ponte.escolher_monitor(monitor)
        self.grafico.limpar()

    def alterar_mudo(self, mudo):
        self.ponte.mudo = mudo

    def trocar_aba(self, indice):
        self.ponte.mudar_modo(indice == 1)
        self.afinador.limpar()
        self.grafico.limpar()

    def atualizar_tela(self):
        if self.stream is None:
            return
        if not self.stream.active:
            erro = self.ponte.erro or 'O stream foi interrompido. Confira os dispositivos.'
            self.parar_audio()
            self.statusBar().showMessage(erro)
            return
        if self.ponte.aviso:
            self.statusBar().showMessage(self.ponte.aviso, 3000)
            self.ponte.aviso = ''
        if self.abas.currentIndex() == 1:
            self.afinador.atualizar(self.ponte.atualizar_afinacao())
        else:
            indice = self.monitor.currentData()
            if indice is None or indice == -1:
                blocos = self.ponte.blocos
            else:
                blocos = self.ponte.cadeia[indice].blocos
            entrada, saida = juntar_blocos(blocos)
            self.grafico.atualizar(entrada, saida, self.ponte.taxa)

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

    def usar_stream(self, stream, config):
        self.stream = stream
        self.ponte = stream
        self.config = config
        self.atualizar_pedais()
        self.atualizar_estado()

    def alternar_audio(self):
        if self.stream is not None:
            self.parar_audio()
        else:
            stream = None
            try:
                stream = abrir_stream(*self.config, anterior=self.ponte)
                stream.start()
                self.usar_stream(stream, self.config)
            except Exception as erro:
                if stream is not None:
                    stream.close()
                QMessageBox.warning(self, 'Erro de áudio', str(erro))

    def configurar_audio(self):
        self.parar_audio()
        dialogo = ConfigurarAudio(self.ponte, self.config)
        if dialogo.exec():
            self.usar_stream(dialogo.stream, dialogo.config)

    def closeEvent(self, evento):
        self.timer.stop()
        self.parar_audio()
        evento.accept()
