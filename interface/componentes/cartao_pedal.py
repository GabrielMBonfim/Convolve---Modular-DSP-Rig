import math
import unicodedata
from time import perf_counter
from interface.componentes.grafico_sinal import MiniEspectro
from PySide6.QtCore import Qt, Signal, QTimer
from PySide6.QtWidgets import (QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QDial, QPushButton, QWidget)

CORES_CATEGORIAS = {
    'saturacao':   {'fundo': '#291c1e', 'borda': '#5e363b', 'destaque': '#eb7c7c'},
    'drive':       {'fundo': '#291c1e', 'borda': '#5e363b', 'destaque': '#eb7c7c'},
    'fuzz':        {'fundo': '#291c1e', 'borda': '#5e363b', 'destaque': '#eb7c7c'},
    'dinamica':    {'fundo': '#192722', 'borda': '#30594a', 'destaque': '#6fd1a8'},
    'modulacao':   {'fundo': '#1c2030', 'borda': '#3b446e', 'destaque': '#8ea2f5'},
    'filtro':      {'fundo': '#282318', 'borda': '#5c4e30', 'destaque': '#e2b96d'},
    'equalizador': {'fundo': '#282318', 'borda': '#5c4e30', 'destaque': '#e2b96d'},
    'eq':          {'fundo': '#282318', 'borda': '#5c4e30', 'destaque': '#e2b96d'},
    'tempo':       {'fundo': '#17252b', 'borda': '#2e5363', 'destaque': '#6bc4e3'},
    'delay':       {'fundo': '#17252b', 'borda': '#2e5363', 'destaque': '#6bc4e3'},
    'espaco':      {'fundo': '#231c2c', 'borda': '#4c3863', 'destaque': '#bd91e8'},
    'reverb':      {'fundo': '#231c2c', 'borda': '#4c3863', 'destaque': '#bd91e8'},
    'neural':      {'fundo': '#271d26', 'borda': '#573b54', 'destaque': '#de8cd6'},
    'ir':          {'fundo': '#271d26', 'borda': '#573b54', 'destaque': '#de8cd6'},
    'gabinete':    {'fundo': '#271d26', 'borda': '#573b54', 'destaque': '#de8cd6'},
    'amp':         {'fundo': '#271d26', 'borda': '#573b54', 'destaque': '#de8cd6'},
}

COR_PADRAO = {'fundo': '#1b222a', 'borda': '#39434e', 'destaque': '#a5acb5'}


def _normalizar_texto(texto):
    limpo = unicodedata.normalize('NFKD', str(texto or ''))
    return limpo.encode('ascii', 'ignore').decode('ascii').lower()


def obter_cores_categoria(categoria):
    chave_limpa = _normalizar_texto(categoria)
    for termo, cores in CORES_CATEGORIAS.items():
        if termo in chave_limpa:
            return cores
    return COR_PADRAO


class ControleParametro(QWidget):
    alterado = Signal(str, float)

    def __init__(self, chave, dados, cor_destaque='#e2b96d'):
        super().__init__()
        self.chave = chave
        self.minimo = dados['min']
        self.maximo = dados['max']
        self.passo = dados['passo']
        self.unidade = dados['unidade']
        quantidade = math.ceil((self.maximo - self.minimo) / self.passo)
        self.valores = []
        for i in range(quantidade + 1):
            valor = min(self.maximo, self.minimo + i * self.passo)
            self.valores.append(round(valor, 8))
        padrao = round(dados['valor'], 8)
        if padrao not in self.valores:
            self.valores.append(padrao)
            self.valores.sort()

        self.setMinimumWidth(46)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(1)

        nome = QLabel(chave.capitalize())
        nome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nome.setStyleSheet('font-size: 10px; color: #c4cdd6;')
        layout.addWidget(nome)

        self.knob = QDial()
        self.knob.setRange(0, len(self.valores) - 1)
        self.knob.setNotchesVisible(True)
        self.knob.setFixedSize(36, 36)
        self.knob.setValue(self.valores.index(padrao))
        layout.addWidget(self.knob, 0, Qt.AlignmentFlag.AlignHCenter)

        self.valor = QLabel()
        self.valor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.valor.setStyleSheet(f'font-size: 10px; font-weight: 600; color: {cor_destaque};')
        layout.addWidget(self.valor)

        self.mostrar_valor(padrao)
        self.knob.valueChanged.connect(self.mudar_valor)

    def definir_valor(self, valor):
        valor = max(self.minimo, min(self.maximo, valor))
        indice = min(
            range(len(self.valores)),
            key=lambda i: abs(self.valores[i] - valor)
        )
        self.knob.setValue(indice)

    def mostrar_valor(self, valor):
        if self.unidade == '%':
            self.valor.setText(f'{valor * 100:g}%')
        else:
            self.valor.setText(f'{valor:g} {self.unidade}')

    def mudar_valor(self, indice):
        valor = self.valores[indice]
        self.mostrar_valor(valor)
        self.alterado.emit(self.chave, valor)


class CartaoPedal(QFrame):
    parametro = Signal(int, str, float)
    ativar = Signal(int, bool)
    mover = Signal(int, int)
    remover = Signal(int)
    substituir = Signal(int)
    inserir = Signal(int)
    restaurar = Signal(int)

    def __init__(self, indice, pedal, total):
        super().__init__()
        self.indice = indice
        efeito = pedal.efeito
        categoria = pedal.item.get('categoria', efeito.categoria)
        nome_texto = pedal.item['nome']
        self.cores = obter_cores_categoria(categoria)
        qtd_params = len(efeito.parametros)

        cat_norm = _normalizar_texto(categoria)
        nome_norm = _normalizar_texto(nome_texto)
        self.eh_delay = ('tempo' in efeito.parametros) or ('tempo' in cat_norm) or ('delay' in nome_norm)
        self.eh_reverb = ('espaco' in cat_norm) or ('reverb' in nome_norm) or ('decay' in efeito.parametros)
        self.tem_led = self.eh_delay or self.eh_reverb
        self.tem_tap = ('tempo' in efeito.parametros) or ('decay' in efeito.parametros)

        self._valores_atuais = {k: float(v['valor']) for k, v in efeito.parametros.items()}
        self.controles_mapa = {}
        self._taps = []
        self._inicio_ciclo = perf_counter() * 1000.0
        self._tap_flash_ate = 0.0
        self._estado_led = None
        self.led = None
        self.botao_tap = None

        largura = max(206 if self.tem_led else 188, qtd_params * 50 + 18)
        self.setObjectName('pedal')
        self.setMinimumWidth(largura)
        self.setMaximumWidth(largura + 14)
        self.setStyleSheet(
            f"QFrame#pedal {{ background: {self.cores['fundo']}; "
            f"border: 1px solid {self.cores['borda']}; border-radius: 8px; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(3)

        topo = QHBoxLayout()
        topo.setSpacing(4)
        cat = QLabel(f'{indice + 1:02d} | {categoria}')
        cat.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {self.cores['destaque']};")
        topo.addWidget(cat)
        topo.addStretch()

        if self.tem_led:
            self.led = QLabel()
            self.led.setFixedSize(10, 10)
            self.led.setToolTip('Indicador de tempo / pulso')
            topo.addWidget(self.led, 0, Qt.AlignmentFlag.AlignVCenter)

        if self.tem_tap:
            self.botao_tap = QPushButton('TAP')
            self.botao_tap.setCursor(Qt.CursorShape.PointingHandCursor)
            self.botao_tap.setToolTip('Clique no ritmo (2+ toques) para definir o tempo')
            self._estilizar_tap(False)
            self.botao_tap.clicked.connect(self.registrar_tap)
            topo.addWidget(self.botao_tap)

        self.ligar = QPushButton('ON' if efeito.ativo else 'OFF')
        self.ligar.setObjectName('toggle')
        self.ligar.setCheckable(True)
        self.ligar.setChecked(efeito.ativo)
        self.ligar.setStyleSheet('padding: 1px 7px; font-size: 11px; font-weight: 700;')
        self.ligar.toggled.connect(self.alternar)
        topo.addWidget(self.ligar)
        layout.addLayout(topo)

        nome = QLabel(nome_texto)
        nome.setToolTip(nome_texto)
        nome.setStyleSheet('font-size: 13px; font-weight: 700;')
        nome.setWordWrap(True)
        layout.addWidget(nome)

        self.controles = QWidget()
        grade = QGridLayout(self.controles)
        grade.setContentsMargins(0, 1, 0, 1)
        grade.setHorizontalSpacing(3)
        grade.setVerticalSpacing(2)
        colunas = qtd_params if qtd_params <= 5 else 4
        for i, (chave, dados) in enumerate(efeito.parametros.items()):
            controle = ControleParametro(chave, dados, self.cores['destaque'])
            controle.alterado.connect(self.mudar_parametro)
            self.controles_mapa[chave] = controle
            grade.addWidget(controle, i // colunas, i % colunas)
        self.controles.setEnabled(efeito.ativo)
        layout.addWidget(self.controles)

        self.mini = MiniEspectro()
        self.mini.hide()
        layout.addWidget(self.mini)
        layout.addStretch()

        acoes = QWidget()
        acoes.setStyleSheet('QPushButton { padding: 2px 5px; font-size: 11px; border-radius: 4px; }')
        layout_acoes = QVBoxLayout(acoes)
        layout_acoes.setContentsMargins(0, 2, 0, 0)
        layout_acoes.setSpacing(3)

        linha = QHBoxLayout()
        linha.setSpacing(3)
        esquerda = QPushButton('←')
        esquerda.setFixedWidth(26)
        esquerda.setEnabled(indice > 0)
        esquerda.clicked.connect(self.esquerda)
        direita = QPushButton('→')
        direita.setFixedWidth(26)
        direita.setEnabled(indice < total - 1)
        direita.clicked.connect(self.direita)
        excluir = QPushButton('Excluir')
        excluir.clicked.connect(self.excluir)
        linha.addWidget(esquerda)
        linha.addWidget(direita)
        linha.addStretch()
        linha.addWidget(excluir)
        layout_acoes.addLayout(linha)

        linha2 = QHBoxLayout()
        linha2.setSpacing(3)
        trocar = QPushButton('Trocar')
        trocar.clicked.connect(self.trocar)
        adicionar = QPushButton('+ Antes')
        adicionar.clicked.connect(self.adicionar)
        restaurar = QPushButton('Restaurar')
        restaurar.setToolTip('Restaurar parâmetros originais')
        restaurar.clicked.connect(self.resetar_parametros)
        linha2.addWidget(trocar)
        linha2.addWidget(adicionar)
        linha2.addWidget(restaurar)
        layout_acoes.addLayout(linha2)

        layout.addWidget(acoes)

        if self.tem_led:
            self._timer_led = QTimer(self)
            self._timer_led.timeout.connect(self._atualizar_led)
            self._timer_led.start(30)
            self._atualizar_led()

    def _estilizar_tap(self, ativo):
        if self.botao_tap is None:
            return
        if ativo:
            self.botao_tap.setStyleSheet(
                f"QPushButton {{ background: {self.cores['destaque']}; color: #14191e; "
                f"border: 1px solid {self.cores['destaque']}; border-radius: 4px; "
                f"padding: 1px 5px; font-size: 10px; font-weight: 800; }}"
            )
        else:
            self.botao_tap.setStyleSheet(
                f"QPushButton {{ background: rgba(255, 255, 255, 0.06); color: {self.cores['destaque']}; "
                f"border: 1px solid {self.cores['borda']}; border-radius: 4px; "
                f"padding: 1px 5px; font-size: 10px; font-weight: 700; }}"
                f"QPushButton:hover {{ border-color: {self.cores['destaque']}; }}"
            )

    def _periodo_led_ms(self):
        if 'tempo' in self._valores_atuais:
            return max(50.0, self._valores_atuais['tempo'])
        if 'decay' in self._valores_atuais:
            decay = self._valores_atuais['decay']
            norm = max(0.0, min(1.0, (decay - 0.4) / 0.56))
            return 260.0 + norm * 840.0
        return 500.0

    def _atualizar_led(self):
        if self.led is None:
            return
        agora_ms = perf_counter() * 1000.0
        if self.botao_tap is not None and self._tap_flash_ate > 0.0 and agora_ms >= self._tap_flash_ate:
            self._tap_flash_ate = 0.0
            self._estilizar_tap(False)

        if not self.ligar.isChecked():
            estado = 'off'
        else:
            periodo = self._periodo_led_ms()
            fase = ((agora_ms - self._inicio_ciclo) % periodo) / periodo
            if self.eh_delay:
                limite_brilho = min(0.24, 90.0 / periodo)
                if fase < limite_brilho:
                    estado = 'brilho'
                elif fase < limite_brilho + 0.12:
                    estado = 'cauda'
                else:
                    estado = 'apagado'
            else:
                if fase < 0.18:
                    estado = 'brilho'
                elif fase < 0.55:
                    estado = 'cauda'
                else:
                    estado = 'apagado'

        if estado == self._estado_led:
            return
        self._estado_led = estado

        if estado == 'brilho':
            self.led.setStyleSheet(
                f"background: {self.cores['destaque']}; border: 1px solid #ffffff; border-radius: 5px;"
            )
        elif estado == 'cauda':
            self.led.setStyleSheet(
                f"background: {self.cores['borda']}; border: 1px solid {self.cores['destaque']}; border-radius: 5px;"
            )
        else:
            self.led.setStyleSheet(
                'background: #181e24; border: 1px solid #39434e; border-radius: 5px;'
            )

    def registrar_tap(self):
        agora = perf_counter()
        if self._taps and (agora - self._taps[-1]) > 2.0:
            self._taps = []
        self._taps.append(agora)
        if len(self._taps) > 5:
            self._taps = self._taps[-5:]

        agora_ms = agora * 1000.0
        self._inicio_ciclo = agora_ms
        self._tap_flash_ate = agora_ms + 120.0
        self._estilizar_tap(True)
        self._estado_led = None
        self._atualizar_led()

        if len(self._taps) >= 2:
            intervalos = [
                (self._taps[i] - self._taps[i - 1]) * 1000.0
                for i in range(1, len(self._taps))
            ]
            media_ms = sum(intervalos) / len(intervalos)
            if 'tempo' in self.controles_mapa:
                self.controles_mapa['tempo'].definir_valor(media_ms)
            elif 'decay' in self.controles_mapa:
                frac = max(0.0, min(1.0, (media_ms - 200.0) / 800.0))
                self.controles_mapa['decay'].definir_valor(0.45 + frac * 0.49)

    def alternar(self, ativo):
        self.ligar.setText('ON' if ativo else 'OFF')
        self.controles.setEnabled(ativo)
        if ativo:
            self._inicio_ciclo = perf_counter() * 1000.0
        self._estado_led = None
        self._atualizar_led()
        self.ativar.emit(self.indice, ativo)

    def mudar_parametro(self, chave, valor):
        self._valores_atuais[chave] = float(valor)
        self.parametro.emit(self.indice, chave, valor)

    def esquerda(self):
        self.mover.emit(self.indice, -1)

    def direita(self):
        self.mover.emit(self.indice, 1)

    def excluir(self):
        self.remover.emit(self.indice)

    def trocar(self):
        self.substituir.emit(self.indice)

    def adicionar(self):
        self.inserir.emit(self.indice)

    def resetar_parametros(self):
        self.restaurar.emit(self.indice)