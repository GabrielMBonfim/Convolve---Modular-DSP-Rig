import math
import unicodedata
from interface.componentes.grafico_sinal import MiniEspectro
from PySide6.QtCore import Qt, Signal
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


def obter_cores_categoria(categoria):
    texto = unicodedata.normalize('NFKD', str(categoria or ''))
    chave_limpa = texto.encode('ascii', 'ignore').decode('ascii').lower()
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

        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 1, 0)
        layout.setSpacing(1)

        nome = QLabel(chave.capitalize())
        nome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        nome.setStyleSheet('font-size: 11px; color: #c4cdd6;')
        layout.addWidget(nome)

        self.knob = QDial()
        self.knob.setRange(0, len(self.valores) - 1)
        self.knob.setNotchesVisible(True)
        self.knob.setFixedSize(42, 42)
        self.knob.setValue(self.valores.index(padrao))
        layout.addWidget(self.knob, 0, Qt.AlignmentFlag.AlignHCenter)

        self.valor = QLabel()
        self.valor.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.valor.setStyleSheet(f'font-size: 11px; font-weight: 600; color: {cor_destaque};')
        layout.addWidget(self.valor)

        self.mostrar_valor(padrao)
        self.knob.valueChanged.connect(self.mudar_valor)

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
        cores = obter_cores_categoria(categoria)

        self.setObjectName('pedal')
        self.setMinimumWidth(205)
        self.setMaximumWidth(245)
        self.setStyleSheet(
            f"QFrame#pedal {{ background: {cores['fundo']}; "
            f"border: 1px solid {cores['borda']}; border-radius: 8px; }}"
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 7, 8, 7)
        layout.setSpacing(4)

        topo = QHBoxLayout()
        topo.setSpacing(4)
        cat = QLabel(f'{indice + 1:02d} | {categoria}')
        cat.setStyleSheet(f"font-size: 11px; font-weight: 700; color: {cores['destaque']};")
        topo.addWidget(cat)
        topo.addStretch()

        self.ligar = QPushButton('ON' if efeito.ativo else 'OFF')
        self.ligar.setObjectName('toggle')
        self.ligar.setCheckable(True)
        self.ligar.setChecked(efeito.ativo)
        self.ligar.setStyleSheet('padding: 2px 7px; font-size: 11px; font-weight: 700;')
        self.ligar.toggled.connect(self.alternar)
        topo.addWidget(self.ligar)
        layout.addLayout(topo)

        nome = QLabel(pedal.item['nome'])
        nome.setStyleSheet('font-size: 14px; font-weight: 700;')
        nome.setWordWrap(True)
        layout.addWidget(nome)

        self.controles = QWidget()
        grade = QGridLayout(self.controles)
        grade.setContentsMargins(0, 2, 0, 2)
        grade.setHorizontalSpacing(4)
        grade.setVerticalSpacing(2)
        for i, (chave, dados) in enumerate(efeito.parametros.items()):
            controle = ControleParametro(chave, dados, cores['destaque'])
            controle.alterado.connect(self.mudar_parametro)
            grade.addWidget(controle, i // 3, i % 3)
        self.controles.setEnabled(efeito.ativo)
        layout.addWidget(self.controles)

        self.mini = MiniEspectro()
        self.mini.hide()
        layout.addWidget(self.mini)
        layout.addStretch()

        acoes = QWidget()
        acoes.setStyleSheet('QPushButton { padding: 3px 6px; font-size: 11px; border-radius: 4px; }')
        layout_acoes = QVBoxLayout(acoes)
        layout_acoes.setContentsMargins(0, 2, 0, 0)
        layout_acoes.setSpacing(3)

        linha = QHBoxLayout()
        linha.setSpacing(3)
        esquerda = QPushButton('←')
        esquerda.setFixedWidth(28)
        esquerda.setEnabled(indice > 0)
        esquerda.clicked.connect(self.esquerda)
        direita = QPushButton('→')
        direita.setFixedWidth(28)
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

    def alternar(self, ativo):
        self.ligar.setText('ON' if ativo else 'OFF')
        self.controles.setEnabled(ativo)
        self.ativar.emit(self.indice, ativo)

    def mudar_parametro(self, chave, valor):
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