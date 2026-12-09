import math
from PySide6.QtWidgets import QWidget, QLabel, QProgressBar, QHBoxLayout


class MedidorAudio(QWidget):
    def __init__(self, nome):
        super().__init__()
        self._ultimo_clipping = None
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(nome))
        self.barra = QProgressBar()
        self.barra.setRange(0, 60)
        self.barra.setTextVisible(False)
        layout.addWidget(self.barra, 1)
        self.valor = QLabel('— dBFS')
        self.valor.setMinimumWidth(75)
        layout.addWidget(self.valor)
        self.clip = QLabel('CLIP')
        layout.addWidget(self.clip)
        self.atualizar(0, False)

    def atualizar(self, pico, clipping):
        if pico <= 0:
            db = -60
            self.valor.setText('— dBFS')
        else:
            db = 20 * math.log10(pico)
            self.valor.setText(f'{db:.1f} dBFS')
        self.barra.setValue(round(max(0, min(60, db + 60))))
        if clipping != self._ultimo_clipping:
            self._ultimo_clipping = clipping
            cor = '#e56161' if clipping else '#76bea5'
            self.barra.setStyleSheet(f'QProgressBar::chunk {{background: {cor};}}')
            self.clip.setStyleSheet(f'color: {cor if clipping else "#59636d"};')