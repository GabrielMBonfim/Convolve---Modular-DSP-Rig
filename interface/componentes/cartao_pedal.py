import math
from interface.componentes.grafico_sinal import MiniEspectro
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QLabel, QVBoxLayout, QHBoxLayout, QGridLayout,
                               QDial, QPushButton, QWidget)


class ControleParametro(QWidget):
    alterado = Signal(str, float)

    def __init__(self, chave, dados):
        super().__init__()
        self.chave = chave
        self.minimo = dados['min']
        self.maximo = dados['max']
        self.passo = dados['passo']
        self.unidade = dados['unidade']
        # Inclui os limites e o valor padrão mesmo quando não caem no passo do knob.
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
        layout.setContentsMargins(2, 2, 2, 2)
        nome = QLabel(chave.capitalize())
        nome.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(nome)
        self.knob = QDial()
        self.knob.setRange(0, len(self.valores) - 1)
        self.knob.setNotchesVisible(True)
        self.knob.setFixedSize(58, 58)
        self.knob.setValue(self.valores.index(padrao))
        layout.addWidget(self.knob, 0, Qt.AlignmentFlag.AlignHCenter)
        self.valor = QLabel()
        self.valor.setAlignment(Qt.AlignmentFlag.AlignCenter)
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
        self.setObjectName('pedal')
        self.setMinimumWidth(235)
        self.setMaximumWidth(310)
        layout = QVBoxLayout(self)
        topo = QHBoxLayout()
        topo.addWidget(QLabel(f'{indice + 1:02d} | {efeito.categoria}'))
        topo.addStretch()
        self.ligar = QPushButton('ON' if efeito.ativo else 'OFF')
        self.ligar.setObjectName('toggle')
        self.ligar.setCheckable(True)
        self.ligar.setChecked(efeito.ativo)
        self.ligar.toggled.connect(self.alternar)
        topo.addWidget(self.ligar)
        layout.addLayout(topo)
        nome = QLabel(pedal.item['nome'])
        nome.setObjectName('sectionTitle')
        nome.setWordWrap(True)
        layout.addWidget(nome)

        self.controles = QWidget()
        grade = QGridLayout(self.controles)
        for i, (chave, dados) in enumerate(efeito.parametros.items()):
            controle = ControleParametro(chave, dados)
            controle.alterado.connect(self.mudar_parametro)
            grade.addWidget(controle, i // 3, i % 3)
        self.controles.setEnabled(efeito.ativo)
        layout.addWidget(self.controles)
        self.mini = MiniEspectro()
        self.mini.hide()
        layout.addWidget(self.mini)
        layout.addStretch()

        linha = QHBoxLayout()
        esquerda = QPushButton('←')
        esquerda.setEnabled(indice > 0)
        esquerda.clicked.connect(self.esquerda)
        direita = QPushButton('→')
        direita.setEnabled(indice < total - 1)
        direita.clicked.connect(self.direita)
        excluir = QPushButton('Excluir')
        excluir.clicked.connect(self.excluir)
        linha.addWidget(esquerda)
        linha.addWidget(direita)
        linha.addStretch()
        linha.addWidget(excluir)
        layout.addLayout(linha)
        linha2 = QHBoxLayout()
        trocar = QPushButton('Trocar')
        trocar.clicked.connect(self.trocar)
        adicionar = QPushButton('+ Antes')
        adicionar.clicked.connect(self.adicionar)
        linha2.addWidget(trocar)
        linha2.addWidget(adicionar)
        layout.addLayout(linha2)
        restaurar = QPushButton('Restaurar parâmetros')
        restaurar.clicked.connect(self.resetar_parametros)
        layout.addWidget(restaurar)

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
