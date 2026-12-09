from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout,
                               QLabel, QComboBox, QPushButton, QMessageBox)
from audio import motor_audio
from interface.ponte_audio import abrir_stream, TAMANHO_BUFFER, CANAIS


class ConfigurarAudio(QDialog):
    def __init__(self, anterior=None, config=None):
        super().__init__()
        self.setWindowTitle('Convolve - Configuração de áudio')
        self.setMinimumWidth(530)
        self.anterior = anterior
        self.stream = None
        self.config = None

        layout = QVBoxLayout(self)
        titulo = QLabel('CONVOLVE.')
        titulo.setObjectName('brand')
        layout.addWidget(titulo)
        layout.addWidget(QLabel('Selecione os dispositivos antes de iniciar.'))

        form = QFormLayout()
        self.api = QComboBox()
        self.taxa = QComboBox()
        self.taxa.addItem('44100 Hz', 44100)
        self.taxa.addItem('48000 Hz', 48000)
        self.buffer = QComboBox()
        for tamanho in [128, 256, 512, 1024]:
            self.buffer.addItem(f'{tamanho} amostras', tamanho)
        self.buffer.setCurrentIndex(self.buffer.findData(TAMANHO_BUFFER))
        self.entrada = QComboBox()
        self.saida = QComboBox()
        self.canal = QComboBox()
        form.addRow('API de áudio', self.api)
        form.addRow('Entrada', self.entrada)
        form.addRow('Canal da guitarra', self.canal)
        form.addRow('Saída', self.saida)
        form.addRow('Taxa de amostragem', self.taxa)
        form.addRow('Buffer', self.buffer)
        layout.addLayout(form)

        self.aviso = QLabel('Use fones de ouvido ou uma interface de áudio para evitar microfonia.')
        self.aviso.setWordWrap(True)
        layout.addWidget(self.aviso)
        botoes = QHBoxLayout()
        atualizar = QPushButton('Atualizar')
        atualizar.clicked.connect(self.carregar)
        cancelar = QPushButton('Cancelar')
        cancelar.clicked.connect(self.reject)
        self.iniciar = QPushButton('Iniciar programa')
        self.iniciar.setObjectName('primary')
        self.iniciar.clicked.connect(self.iniciar_audio)
        botoes.addWidget(atualizar)
        botoes.addStretch()
        botoes.addWidget(cancelar)
        botoes.addWidget(self.iniciar)
        layout.addLayout(botoes)

        self.entrada.currentIndexChanged.connect(self.carregar_canais)
        for nome in ['Windows WDM-KS', 'Windows WASAPI', 'Windows DirectSound', 'MME']:
            for api in motor_audio.sd.query_hostapis():
                if api['name'] == nome:
                    self.api.addItem(nome)
                    break

        self.api.currentIndexChanged.connect(self.trocar_api)
        self.trocar_api()
        if config is not None:
            self.restaurar_config(config)

    def restaurar_config(self, config):
        entrada, saida, canal, taxa, api, buffer = config
        self.buffer.setCurrentIndex(self.buffer.findData(buffer))
        indice = self.api.findText(api)
        if indice < 0:
            return
        self.api.setCurrentIndex(indice)
        for i in range(self.entrada.count()):
            if self.entrada.itemData(i)[0] == entrada:
                self.entrada.setCurrentIndex(i)
                break
        indice_saida = self.saida.findData(saida)
        if indice_saida >= 0:
            self.saida.setCurrentIndex(indice_saida)
        indice_canal = self.canal.findData(canal)
        if indice_canal >= 0:
            self.canal.setCurrentIndex(indice_canal)
        indice_taxa = self.taxa.findData(taxa)
        if indice_taxa >= 0:
            self.taxa.setCurrentIndex(indice_taxa)

    def trocar_api(self, indice=None):
        if self.api.currentText() == 'Windows WASAPI':
            self.taxa.setCurrentIndex(1)
        else:
            self.taxa.setCurrentIndex(0)
        self.carregar()

    def carregar(self):
        self.entrada.clear()
        self.saida.clear()
        self.iniciar.setEnabled(False)
        try:
            api = self.api.currentText()
            entradas = motor_audio.selecionar_dispositivo('entrada', api, apenas_listar=True)
            saidas = motor_audio.selecionar_dispositivo('saida', api, apenas_listar=True)
            for id_real, nome, canais in entradas:
                self.entrada.addItem(f'{nome} (ID {id_real})', (id_real, canais))
            for id_real, nome, canais in saidas:
                self.saida.addItem(f'{nome} (ID {id_real})', id_real)
            # No WASAPI, começa pelos dispositivos padrão do Windows.
            if api == 'Windows WASAPI':
                for dados_api in motor_audio.sd.query_hostapis():
                    if dados_api['name'] == api:
                        for i in range(self.entrada.count()):
                            if self.entrada.itemData(i)[0] == dados_api['default_input_device']:
                                self.entrada.setCurrentIndex(i)
                                break
                        indice_saida = self.saida.findData(dados_api['default_output_device'])
                        if indice_saida >= 0:
                            self.saida.setCurrentIndex(indice_saida)
                        break
            self.aviso.setText('Use fones de ouvido para evitar microfonia.')
            self.carregar_canais()
            self.iniciar.setEnabled(self.entrada.count() > 0 and self.saida.count() > 0)
        except Exception as erro:
            self.aviso.setText(f'{erro}\nConecte os dispositivos e clique em Atualizar.')

    def carregar_canais(self, indice=None):
        self.canal.clear()
        dados = self.entrada.currentData()
        if dados is not None:
            quantidade = min(CANAIS, dados[1])
            for i in range(quantidade):
                self.canal.addItem(f'Canal {i + 1}', i)
            # O motor original usava o canal 2.
            if self.api.currentText() == 'Windows WASAPI':
                self.canal.setCurrentIndex(0)
            else:
                self.canal.setCurrentIndex(quantidade - 1)

    def iniciar_audio(self):
        if self.entrada.currentData() is None or self.saida.currentData() is None or self.canal.currentData() is None:
            QMessageBox.warning(self, 'Erro de áudio', 'Selecione a entrada, a saída e o canal.')
            return
        entrada = self.entrada.currentData()[0]
        saida = self.saida.currentData()
        canal = self.canal.currentData()
        taxa = self.taxa.currentData()
        api = self.api.currentText()
        buffer = self.buffer.currentData()
        stream = None
        try:
            stream = abrir_stream(entrada, saida, canal, taxa, api, buffer, self.anterior)
            stream.start()
        except Exception as erro:
            if stream is not None:
                stream.close()
            QMessageBox.warning(self, 'Erro de áudio',
                                f'Não foi possível iniciar o áudio.\n{erro}\n\n'
                                'Confira os canais e dispositivos. Tente outra taxa, API ou um buffer maior.')
            return

        self.stream = stream
        self.config = (entrada, saida, canal, taxa, api, buffer)
        self.accept()
