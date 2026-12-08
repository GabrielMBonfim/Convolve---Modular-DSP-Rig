from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel
from processamento.afinador import frequencia_para_nota


class PainelAfinador(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.addStretch()
        titulo = QLabel('AFINADOR CROMÁTICO')
        titulo.setObjectName('eyebrow')
        titulo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(titulo)

        self.nota = QLabel('—')
        self.nota.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.nota.setStyleSheet('font-size: 80px; font-weight: bold; color: #e2b96d;')
        layout.addWidget(self.nota)
        self.medida = QLabel('Toque uma corda')
        self.medida.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.medida)

        # Cada bloco representa uma posição do ponteiro.
        linha = QHBoxLayout()
        linha.setSpacing(4)
        self.blocos = []
        for i in range(31):
            bloco = QLabel()
            bloco.setMinimumWidth(6)
            bloco.setFixedHeight(42 if i == 15 else 28)
            linha.addWidget(bloco, 1, Qt.AlignmentFlag.AlignVCenter)
            self.blocos.append(bloco)
        layout.addLayout(linha)

        escala = QHBoxLayout()
        escala.addWidget(QLabel('-50 cents'))
        escala.addStretch()
        escala.addWidget(QLabel('0'))
        escala.addStretch()
        escala.addWidget(QLabel('+50 cents'))
        layout.addLayout(escala)
        self.aviso = QLabel('Sem sinal')
        self.aviso.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.aviso)
        layout.addStretch()
        self.limpar()

    def desenhar_barra(self, pos=None, cor='#444c56'):
        for i, bloco in enumerate(self.blocos):
            fundo = '#303942'
            if i == 15:
                fundo = '#68727c'
            if i == pos:
                fundo = cor
            bloco.setStyleSheet(f'background: {fundo}; border-radius: 3px;')

    def atualizar(self, frequencia):
        if frequencia is None:
            self.limpar()
            return
        # A função original retorna "nota: E2, 0.00".
        texto_nota = frequencia_para_nota(frequencia)
        nota, cents = texto_nota.split(',')
        nota = nota.replace('nota:', '').strip()
        cents = float(cents)
        self.nota.setText(nota)
        self.medida.setText(f'{frequencia:.2f} Hz  |  {cents:+.2f} cents')
        pos = round((max(-50, min(50, cents)) + 50) / 100 * 30)
        if abs(cents) <= 3:
            cor = '#65c891'
            texto = 'Afinado'
        elif cents < 0:
            cor = '#e2b96d'
            texto = 'Abaixo da nota'
        else:
            cor = '#e77e78'
            texto = 'Acima da nota'
        self.desenhar_barra(pos, cor)
        self.aviso.setText(texto)
        self.aviso.setStyleSheet(f'color: {cor};')

    def limpar(self):
        self.nota.setText('—')
        self.medida.setText('Toque uma corda')
        self.aviso.setText('Sem sinal')
        self.aviso.setStyleSheet('color: #9aa5b0;')
        self.desenhar_barra()
