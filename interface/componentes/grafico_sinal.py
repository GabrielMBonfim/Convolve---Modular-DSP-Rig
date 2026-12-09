import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout


def espectro_db(sinal, fs):
    n = len(sinal)
    janela = np.hanning(n)
    f = np.fft.rfftfreq(n, 1 / fs)
    mag = np.abs(np.fft.rfft(sinal * janela)) / janela.sum()
    if n % 2 == 0:
        mag[1:-1] *= 2
    else:
        mag[1:] *= 2
    return f, 20 * np.log10(np.maximum(mag, 1e-6))


class MiniEspectro(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(4)

        fonte_eixo = QFont('Segoe UI', 7)
        self.tempo = pg.PlotWidget()
        self.espectro = pg.PlotWidget()
        for grafico in (self.tempo, self.espectro):
            grafico.setBackground('#14191e')
            grafico.showGrid(x=True, y=True, alpha=0.15)
            grafico.setFixedHeight(62)
            grafico.setClipToView(True)
            grafico.setDownsampling(auto=True, mode='peak')
            grafico.enableAutoRange(False, False)
            grafico.getAxis('left').setWidth(28)
            grafico.getAxis('bottom').setHeight(15)
            grafico.getAxis('left').setTickFont(fonte_eixo)
            grafico.getAxis('bottom').setTickFont(fonte_eixo)
            layout.addWidget(grafico)

        self.tempo.setYRange(-1.05, 1.05, padding=0)
        self.espectro.setYRange(-100, 6, padding=0)
        self._fs_configurado = None

        self.t_entrada = self.tempo.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.t_saida = self.tempo.plot(pen=pg.mkPen('#e2b96d', width=1))
        self.f_entrada = self.espectro.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.f_saida = self.espectro.plot(pen=pg.mkPen('#e2b96d', width=1))

    def atualizar(self, entrada, saida, fs):
        if len(entrada) < 4 or len(saida) < 4:
            self.limpar()
            return

        n = min(len(entrada), len(saida), 1024)
        entrada = entrada[-n:]
        saida = saida[-n:]

        tempo_ms = np.arange(n) * 1000 / fs
        limite_hz = min(5000, fs / 2)
        if self._fs_configurado != (fs, n):
            self._fs_configurado = (fs, n)
            self.tempo.setXRange(0, float(tempo_ms[-1]), padding=0)
            self.espectro.setXRange(0, limite_hz, padding=0)

        self.t_entrada.setData(tempo_ms, entrada)
        self.t_saida.setData(tempo_ms, saida)

        f_in, db_in = espectro_db(entrada, fs)
        f_out, db_out = espectro_db(saida, fs)
        mascara = f_in <= limite_hz
        self.f_entrada.setData(f_in[mascara], db_in[mascara])
        self.f_saida.setData(f_out[mascara], db_out[mascara])

    def limpar(self):
        for curva in (self.t_entrada, self.t_saida, self.f_entrada, self.f_saida):
            curva.setData([], [])


class GraficoSinal(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.espectro_completo = False
        self._config_eixos = None

        self.tempo = pg.PlotWidget(title='Sinal no tempo')
        self.espectro = pg.PlotWidget(title='Espectro de magnitude')
        for grafico in (self.tempo, self.espectro):
            grafico.setBackground('#14191e')
            grafico.showGrid(x=True, y=True, alpha=0.15)
            grafico.addLegend(offset=(10, 10))
            grafico.setMinimumHeight(115)
            grafico.setClipToView(True)
            grafico.setDownsampling(auto=True, mode='peak')
            grafico.enableAutoRange(False, False)
            layout.addWidget(grafico)

        self.tempo.setLabel('bottom', 'Tempo', units='ms')
        self.tempo.setLabel('left', 'Amplitude')
        self.tempo.setYRange(-1.05, 1.05, padding=0)
        self.espectro.setLabel('bottom', 'Frequência', units='Hz')
        self.espectro.setLabel('left', 'Magnitude', units='dBFS')
        self.espectro.setYRange(-100, 6, padding=0)

        self.t_in = self.tempo.plot(pen=pg.mkPen('#80a9c4', width=1), name='Entrada')
        self.t_out = self.tempo.plot(pen=pg.mkPen('#e2b96d', width=1), name='Saída')
        self.f_in = self.espectro.plot(pen=pg.mkPen('#80a9c4', width=1), name='Entrada')
        self.f_out = self.espectro.plot(pen=pg.mkPen('#e2b96d', width=1), name='Saída')

    def atualizar(self, entrada, saida, fs):
        n = min(len(entrada), len(saida), 2048)
        if n < 4:
            self.limpar()
            return

        entrada = entrada[-n:]
        saida = saida[-n:]

        n_tempo = min(n, 1024)
        t = np.arange(n_tempo) * 1000 / fs
        limite = fs / 2 if self.espectro_completo else min(5000, fs / 2)

        if self._config_eixos != (fs, n_tempo, limite):
            self._config_eixos = (fs, n_tempo, limite)
            self.tempo.setXRange(0, float(t[-1]), padding=0)
            self.espectro.setXRange(0, limite, padding=0)

        self.t_in.setData(t, entrada[-n_tempo:])
        self.t_out.setData(t, saida[-n_tempo:])

        f_in, db_in = espectro_db(entrada, fs)
        f_out, db_out = espectro_db(saida, fs)
        mascara = f_in <= limite
        self.f_in.setData(f_in[mascara], db_in[mascara])
        self.f_out.setData(f_out[mascara], db_out[mascara])

    def limpar(self):
        for curva in (self.t_in, self.t_out, self.f_in, self.f_out):
            curva.setData([], [])