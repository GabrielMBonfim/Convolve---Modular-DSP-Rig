from pathlib import Path
from time import perf_counter
from PySide6.QtCore import QTimer, Qt, QSize
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QCursor
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QLabel, QPushButton, QTabWidget, QMessageBox,
                               QScrollArea, QComboBox, QSlider, QCheckBox,
                               QFileDialog, QMenu)
from interface.ponte_audio import abrir_stream, catalogo_efeitos, PedalMonitorado, juntar_blocos
from interface.componentes.painel_afinador import PainelAfinador
from interface.componentes.grafico_sinal import GraficoSinal
from interface.componentes.cartao_pedal import CartaoPedal, obter_cores_categoria
from interface.configurar_audio import ConfigurarAudio
from interface.componentes.medidor_audio import MedidorAudio
from interface.presets import salvar_preset, carregar_preset


def criar_icone_categoria(cor_hex):
    pixmap = QPixmap(12, 12)
    pixmap.fill(Qt.GlobalColor.transparent)
    pintor = QPainter(pixmap)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setBrush(QColor(cor_hex))
    pintor.setPen(Qt.PenStyle.NoPen)
    pintor.drawRoundedRect(1, 1, 10, 10, 3, 3)
    pintor.end()
    return QIcon(pixmap)


class JanelaPrincipal(QMainWindow):
    def __init__(self, stream, config):
        super().__init__()
        self.stream = stream
        self.ponte = stream
        self.config = config
        self.catalogo = catalogo_efeitos()
        self.contador_tela = 0
        self.cartoes = []
        self.gravacao_pendente = None
        self.setWindowTitle('Convolve - Modular DSP Rig')
        self.resize(1150, 820)
        self.setMinimumSize(680, 600)

        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(6)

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
        self.mudo = QPushButton()
        self.mudo.setObjectName('muteButton')
        self.mudo.setCheckable(True)
        self.mudo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mudo.setChecked(self.ponte.mudo)
        self.atualizar_texto_mudo(self.ponte.mudo)
        self.mudo.toggled.connect(self.alterar_mudo)
        caixa.addWidget(self.mudo, 0, Qt.AlignmentFlag.AlignHCenter)
        self.abas.addTab(pagina_afinador, 'Afinador')
        self.abas.currentChanged.connect(self.trocar_aba)

        self.latencia = QLabel()
        self.latencia.setObjectName('muted')
        layout.addWidget(self.latencia)
        self.desempenho = QLabel()
        self.desempenho.setObjectName('muted')
        layout.addWidget(self.desempenho)
        self.atualizar_pedais()
        self.atualizar_estado()

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.atualizar_tela)
        self.timer.start(50)

    def montar_pedaleira(self):
        pagina = QWidget()
        rack = QVBoxLayout(pagina)
        rack.setContentsMargins(10, 8, 10, 8)
        rack.setSpacing(6)

        titulo = QLabel('Cadeia de sinal')
        titulo.setObjectName('sectionTitle')
        rack.addWidget(titulo)

        menu = QHBoxLayout()
        menu.setSpacing(6)
        self.lista_efeitos = QComboBox()
        self.lista_efeitos.setIconSize(QSize(12, 12))
        for i, item in enumerate(self.catalogo):
            categoria = item.get('categoria', '')
            cores = obter_cores_categoria(categoria)
            icone = criar_icone_categoria(cores['destaque'])
            self.lista_efeitos.addItem(icone, f"{categoria} | {item['nome']}")
            self.lista_efeitos.setItemData(i, QColor(cores['fundo']), Qt.ItemDataRole.BackgroundRole)
            self.lista_efeitos.setItemData(i, QColor(cores['destaque']), Qt.ItemDataRole.ForegroundRole)
        menu.addWidget(self.lista_efeitos, 1)

        adicionar = QPushButton('+ Adicionar pedal')
        adicionar.setObjectName('primary')
        adicionar.clicked.connect(self.adicionar_pedal)
        menu.addWidget(adicionar)
        arquivo = QPushButton('Carregar IR (.wav)')
        arquivo.clicked.connect(self.carregar_ir)
        menu.addWidget(arquivo)
        rack.addLayout(menu)

        linha = QHBoxLayout()
        linha.setSpacing(8)
        self.bypass = QCheckBox('Bypass geral')
        self.bypass.setChecked(self.ponte.bypass)
        self.bypass.toggled.connect(self.alterar_bypass)
        linha.addWidget(self.bypass)
        self.mini = QCheckBox('Mini gráficos')
        self.mini.setChecked(self.ponte.mini)
        self.mini.toggled.connect(self.alterar_mini)
        linha.addWidget(self.mini)
        linha.addStretch()
        salvar = QPushButton('Salvar preset')
        salvar.clicked.connect(self.salvar)
        linha.addWidget(salvar)
        abrir = QPushButton('Carregar preset')
        abrir.clicked.connect(self.carregar)
        linha.addWidget(abrir)
        rack.addLayout(linha)

        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setMinimumHeight(235)
        self.area.setMaximumHeight(245)
        self.conteudo = QWidget()
        self.linha_pedais = QHBoxLayout(self.conteudo)
        self.linha_pedais.setContentsMargins(8, 6, 8, 6)
        self.linha_pedais.setSpacing(6)
        self.linha_pedais.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.area.setWidget(self.conteudo)
        rack.addWidget(self.area)

        ganhos = QHBoxLayout()
        self.ganho_in, self.valor_in = self.criar_ganho(ganhos, 'Ganho IN', self.ponte.ganho_in)
        self.ganho_out, self.valor_out = self.criar_ganho(ganhos, 'Ganho OUT', self.ponte.ganho_out)
        self.ganho_in.valueChanged.connect(self.alterar_ganho_in)
        self.ganho_out.valueChanged.connect(self.alterar_ganho_out)
        rack.addLayout(ganhos)

        medidores = QHBoxLayout()
        self.medidor_in = MedidorAudio('IN')
        self.medidor_out = MedidorAudio('OUT')
        medidores.addWidget(self.medidor_in, 1)
        medidores.addWidget(self.medidor_out, 1)
        rack.addLayout(medidores)

        gravar = QHBoxLayout()
        self.botao_gravar = QPushButton('Gravar áudio')
        self.botao_gravar.clicked.connect(self.alternar_gravacao)
        gravar.addWidget(self.botao_gravar)
        self.botao_exportar = QPushButton('Exportar WAV')
        self.botao_exportar.setEnabled(False)
        self.botao_exportar.clicked.connect(self.exportar_gravacao)
        gravar.addWidget(self.botao_exportar)
        self.tempo_gravacao = QLabel('Até 60 s | entrada e saída')
        gravar.addWidget(self.tempo_gravacao, 1)
        rack.addLayout(gravar)

        linha_mon = QHBoxLayout()
        linha_mon.addWidget(QLabel('Monitor de sinal:'))
        self.monitor = QComboBox()
        self.monitor.currentIndexChanged.connect(self.trocar_monitor)
        linha_mon.addWidget(self.monitor, 1)
        completo = QCheckBox('Espectro completo')
        completo.toggled.connect(self.alterar_espectro)
        linha_mon.addWidget(completo)
        rack.addLayout(linha_mon)

        self.grafico = GraficoSinal()
        rack.addWidget(self.grafico, 1)

        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(pagina)
        self.abas.addTab(rolagem, 'Pedaleira')

    def criar_ganho(self, layout, nome, valor):
        layout.addWidget(QLabel(nome))
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(-30, 12)
        slider.setValue(int(valor))
        layout.addWidget(slider, 1)
        texto = QLabel(f'{valor:+g} dB')
        texto.setMinimumWidth(52)
        layout.addWidget(texto)
        return slider, texto

    def alterar_ganho_in(self, valor):
        self.ponte.ganho_in = valor
        self.valor_in.setText(f'{valor:+g} dB')

    def alterar_ganho_out(self, valor):
        self.ponte.ganho_out = valor
        self.valor_out.setText(f'{valor:+g} dB')

    def _ajustar_altura_area(self, mini_ativo):
        self.area.setMinimumHeight(375 if mini_ativo else 235)
        self.area.setMaximumHeight(385 if mini_ativo else 245)

    def atualizar_pedais(self):
        scroll_anterior = self.area.horizontalScrollBar().value()
        self.cartoes = []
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
            cartao.restaurar.connect(self.restaurar_pedal)
            cartao.mini.setVisible(self.mini.isChecked())
            self.cartoes.append(cartao)
            self.linha_pedais.addWidget(cartao)
            if i < total - 1:
                self.linha_pedais.addWidget(QLabel('→'))
        self._ajustar_altura_area(self.mini.isChecked())
        self.linha_pedais.addWidget(QLabel('→ OUT'))
        self.linha_pedais.addStretch()
        self.area.horizontalScrollBar().setValue(scroll_anterior)

        self.monitor.blockSignals(True)
        self.monitor.clear()
        self.monitor.addItem('Cadeia completa (IN / OUT)', -1)
        for i, pedal in enumerate(self.ponte.cadeia):
            self.monitor.addItem(f"{i + 1}. {pedal.item['nome']}", i)
        self.monitor.blockSignals(False)
        self.trocar_monitor()

    def _escolher_item_menu(self):
        menu = QMenu(self)
        grupos = {}
        for item in self.catalogo:
            cat = item.get('categoria', 'Outros')
            grupos.setdefault(cat, []).append(item)

        for cat, itens in grupos.items():
            cores = obter_cores_categoria(cat)
            icone = criar_icone_categoria(cores['destaque'])
            submenu = menu.addMenu(icone, cat)
            for item in itens:
                acao = submenu.addAction(icone, item['nome'])
                acao.setData(item)

        menu.addSeparator()
        acao_ir = menu.addAction('Carregar IR (.wav)...')
        acao_ir.setData('__IR__')

        escolhida = menu.exec(QCursor.pos())
        if escolhida is None:
            return None

        dados = escolhida.data()
        if dados == '__IR__':
            caminho, _ = QFileDialog.getOpenFileName(
                self, 'Escolher resposta ao impulso', '', 'Áudio WAV (*.wav)'
            )
            if not caminho:
                return None
            return {
                'nome': f'Gabinete ({Path(caminho).stem})',
                'categoria': 'Neural/IR',
                'modulo': 'gabinete',
                'ir': caminho,
            }
        return dados

    def criar_pedal(self, item=None):
        if item is None:
            indice = self.lista_efeitos.currentIndex()
            if indice < 0:
                return None
            item = self.catalogo[indice]
        try:
            return PedalMonitorado(item, self.ponte.taxa, self.ponte.buffer)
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
        item = self._escolher_item_menu()
        if item is None:
            return
        pedal = self.criar_pedal(item)
        if pedal is not None:
            with self.ponte.trava:
                self.ponte.cadeia.inserir(indice, pedal)
            self.atualizar_pedais()

    def substituir_pedal(self, indice):
        item = self._escolher_item_menu()
        if item is None:
            return
        pedal = self.criar_pedal(item)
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

    def restaurar_pedal(self, indice):
        antigo = self.ponte.cadeia[indice]
        pedal = self.criar_pedal(antigo.item)
        if pedal is not None:
            pedal.efeito.ativo = antigo.efeito.ativo
            with self.ponte.trava:
                self.ponte.cadeia.substituir(indice, pedal)
            self.atualizar_pedais()

    def alterar_bypass(self, ativo):
        self.ponte.mudar_bypass(ativo)
        self.grafico.limpar()

    def alterar_mini(self, ativo):
        self.ponte.mudar_mini(ativo)
        self._ajustar_altura_area(ativo)
        for cartao in self.cartoes:
            cartao.mini.setVisible(ativo)
            cartao.mini.atualizar([], [], self.ponte.taxa)

    def alterar_espectro(self, ativo):
        self.grafico.espectro_completo = ativo
        limite = self.ponte.taxa / 2 if ativo else 5000
        self.grafico.espectro.setXRange(0, limite, padding=0)

    def salvar(self):
        caminho, _ = QFileDialog.getSaveFileName(self, 'Salvar preset', 'preset.json', 'JSON (*.json)')
        if not caminho:
            return
        try:
            salvar_preset(caminho, self.ponte)
            self.statusBar().showMessage('Preset salvo.', 3000)
        except Exception as erro:
            QMessageBox.warning(self, 'Erro ao salvar', str(erro))

    def carregar(self):
        caminho, _ = QFileDialog.getOpenFileName(self, 'Carregar preset', '', 'JSON (*.json)')
        if not caminho:
            return
        try:
            cadeia, ganho_in, ganho_out, bypass = carregar_preset(
                caminho, self.catalogo, self.ponte.taxa, self.ponte.buffer)
            with self.ponte.trava:
                self.ponte.cadeia = cadeia
                self.ponte.ganho_in = ganho_in
                self.ponte.ganho_out = ganho_out
                self.ponte.bypass = bypass
            self.ganho_in.setValue(round(ganho_in))
            self.ganho_out.setValue(round(ganho_out))
            self.alterar_ganho_in(round(ganho_in))
            self.alterar_ganho_out(round(ganho_out))
            self.bypass.setChecked(bypass)
            self.atualizar_pedais()
        except Exception as erro:
            QMessageBox.warning(self, 'Erro ao carregar preset', str(erro))

    def alternar_gravacao(self):
        if self.ponte.gravacao is not None:
            self.finalizar_gravacao()
        elif self.stream is not None:
            if self.gravacao_pendente is not None:
                resposta = QMessageBox.question(self, 'Nova gravação',
                    'Descartar a gravação anterior que ainda não foi exportada?')
                if resposta != QMessageBox.StandardButton.Yes:
                    return
            self.ponte.iniciar_gravacao()
            self.gravacao_pendente = None
            self.botao_exportar.setEnabled(False)
            self.botao_gravar.setText('Parar gravação')

    def finalizar_gravacao(self):
        gravacao = self.ponte.parar_gravacao()
        if gravacao is not None and gravacao.posicao > 0:
            self.gravacao_pendente = gravacao
            self.tempo_gravacao.setText(f'{gravacao.posicao / gravacao.taxa:.1f} s gravados')
        self.botao_gravar.setText('Gravar áudio')
        self.botao_exportar.setEnabled(self.gravacao_pendente is not None)

    def exportar_gravacao(self):
        if self.gravacao_pendente is None:
            return
        caminho, _ = QFileDialog.getSaveFileName(self, 'Exportar entrada e saída', 'gravacao.wav', 'WAV (*.wav)')
        if caminho:
            try:
                base = Path(caminho).with_suffix('')
                if any(Path(str(base) + '_' + nome + '.wav').exists() for nome in ('entrada', 'saida')):
                    resposta = QMessageBox.question(self, 'Exportar', 'Substituir os arquivos WAV existentes?')
                    if resposta != QMessageBox.StandardButton.Yes:
                        return
                self.gravacao_pendente.salvar(caminho)
                self.gravacao_pendente = None
                self.botao_exportar.setEnabled(False)
                self.tempo_gravacao.setText('WAV de entrada e saída exportados.')
            except Exception as erro:
                QMessageBox.warning(self, 'Erro ao exportar', str(erro))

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

    def atualizar_texto_mudo(self, mudo):
        if mudo:
            self.mudo.setText('●  SAÍDA SILENCIADA AO AFINAR')
        else:
            self.mudo.setText('○  SOM LIMPO ATIVO AO AFINAR')

    def alterar_mudo(self, mudo):
        self.ponte.mudo = mudo
        self.atualizar_texto_mudo(mudo)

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
        self.atualizar_medidores()
        if self.abas.currentIndex() == 1:
            self.afinador.atualizar(self.ponte.atualizar_afinacao())
        else:
            if self.contador_tela % 2 == 0:
                indice = self.monitor.currentData()
                if indice is None or indice == -1:
                    blocos = self.ponte.blocos
                else:
                    blocos = self.ponte.cadeia[indice].blocos
                entrada, saida = juntar_blocos(blocos)
                self.grafico.atualizar(entrada, saida, self.ponte.taxa)
            if self.mini.isChecked() and self.contador_tela % 4 == 0:
                for cartao, pedal in zip(self.cartoes, self.ponte.cadeia):
                    entrada, saida = juntar_blocos(pedal.blocos)
                    cartao.mini.atualizar(entrada, saida, self.ponte.taxa)

    def atualizar_medidores(self):
        self.contador_tela += 1
        agora = perf_counter()
        clip_in, clip_out = self.ponte.ultimo_clip
        self.medidor_in.atualizar(self.ponte.picos[0], agora - clip_in < 0.5)
        self.medidor_out.atualizar(self.ponte.picos[1], agora - clip_out < 0.5)
        if self.contador_tela % 4 == 0:
            tempo = self.ponte.tempo_bloco
            limite = 1000 * self.ponte.buffer / self.ponte.taxa
            carga = self.stream.stream.cpu_load * 100
            self.desempenho.setText(f'CPU do stream: {carga:.1f}% | Bloco: {tempo:.2f} / {limite:.2f} ms | '
                f'Avisos de áudio: {self.ponte.falhas} | Blocos silenciados: {self.ponte.blocos_perdidos}')
        gravacao = self.ponte.gravacao
        if gravacao is not None:
            self.tempo_gravacao.setText(f'Gravando: {gravacao.posicao / gravacao.taxa:.1f} / 60 s')
            if gravacao.cheia:
                self.finalizar_gravacao()

    def atualizar_estado(self):
        if self.stream is None:
            self.estado.setText('Áudio parado')
            self.botao_audio.setText('Iniciar áudio')
            self.latencia.setText('Latência estimada: —')
            self.desempenho.setText('Áudio parado')
            self.botao_gravar.setEnabled(False)
        else:
            self.botao_gravar.setEnabled(True)
            self.estado.setText('Áudio ativo')
            self.botao_audio.setText('Parar áudio')
            entrada, saida = self.stream.latency
            self.latencia.setText(f'{self.config[4]} | {self.stream.samplerate:.0f} Hz | {self.ponte.buffer} amostras | '
                                  f'Entrada: {entrada*1000:.2f} ms | '
                                  f'Saída: {saida*1000:.2f} ms | Total estimado: {(entrada+saida)*1000:.2f} ms')

    def parar_audio(self):
        self.finalizar_gravacao()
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
        self.medidor_in.atualizar(0, False)
        self.medidor_out.atualizar(0, False)
        for cartao in self.cartoes:
            cartao.mini.atualizar([], [], self.ponte.taxa)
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
        estava_ativo = self.stream is not None
        self.parar_audio()
        dialogo = ConfigurarAudio(self.ponte, self.config)
        if dialogo.exec():
            self.usar_stream(dialogo.stream, dialogo.config)
        elif estava_ativo:
            self.alternar_audio()

    def closeEvent(self, evento):
        self.finalizar_gravacao()
        if self.gravacao_pendente is not None:
            resposta = QMessageBox.question(self, 'Sair', 'Sair sem exportar a gravação?')
            if resposta != QMessageBox.StandardButton.Yes:
                evento.ignore()
                return
        self.timer.stop()
        self.parar_audio()
        evento.accept()