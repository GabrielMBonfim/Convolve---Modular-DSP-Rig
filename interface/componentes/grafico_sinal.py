import numpy as np
import pyqtgraph as pg
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QWidget, QVBoxLayout


class AnalisadorFFT:
    def __init__(self):
        self._chave = None
        self._janela = None
        self._soma_janela = 1.0
        self._freqs = None
        self._mascara = None
        self._par = True

    def calcular(self, sinal, fs, limite_hz):
        n = len(sinal)
        chave = (n, fs, limite_hz)
        if chave != self._chave:
            self._chave = chave
            self._janela = np.hanning(n).astype(np.float32)
            self._soma_janela = float(self._janela.sum())
            freqs = np.fft.rfftfreq(n, 1.0 / fs)
            self._mascara = freqs <= limite_hz
            self._freqs = freqs[self._mascara]
            self._par = (n % 2 == 0)

        mag = np.abs(np.fft.rfft(sinal * self._janela)) / self._soma_janela
        if self._par:
            mag[1:-1] *= 2.0
        else:
            mag[1:] *= 2.0
        db = 20.0 * np.log10(np.maximum(mag[self._mascara], 1e-6))
        return self._freqs, db


class MiniEspectro(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(4)

        self._fft_in = AnalisadorFFT()
        self._fft_out = AnalisadorFFT()
        self._config_tempo = None
        self._tempo_ms = None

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

        self.t_entrada = self.tempo.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.t_saida = self.tempo.plot(pen=pg.mkPen('#e2b96d', width=1))
        self.f_entrada = self.espectro.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.f_saida = self.espectro.plot(pen=pg.mkPen('#e2b96d', width=1))

    def atualizar(self, entrada, saida, fs):
        if len(entrada) < 4 or len(saida) < 4:
            self.limpar()
            return

        # 512 amostras (~11.6 ms) deixam a onda mais legível e garantem 30 FPS leves
        n = min(len(entrada), len(saida), 512)
        entrada = entrada[-n:]
        saida = saida[-n:]
        limite_hz = min(5000.0, fs / 2.0)

        if self._config_tempo != (fs, n):
            self._config_tempo = (fs, n)
            self._tempo_ms = np.arange(n, dtype=np.float32) * (1000.0 / fs)
            self.tempo.setXRange(0, float(self._tempo_ms[-1]), padding=0)
            self.espectro.setXRange(0, limite_hz, padding=0)

        self.t_entrada.setData(self._tempo_ms, entrada)
        self.t_saida.setData(self._tempo_ms, saida)
        self.f_entrada.setData(*self._fft_in.calcular(entrada, fs, limite_hz))
        self.f_saida.setData(*self._fft_out.calcular(saida, fs, limite_hz))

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
        self._tempo_ms = None
        self._fft_in = AnalisadorFFT()
        self._fft_out = AnalisadorFFT()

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
        limite = fs / 2.0 if self.espectro_completo else min(5000.0, fs / 2.0)

        if self._config_eixos != (fs, n_tempo, limite):
            self._config_eixos = (fs, n_tempo, limite)
            self._tempo_ms = np.arange(n_tempo, dtype=np.float32) * (1000.0 / fs)
            self.tempo.setXRange(0, float(self._tempo_ms[-1]), padding=0)
            self.espectro.setXRange(0, limite, padding=0)

        self.t_in.setData(self._tempo_ms, entrada[-n_tempo:])
        self.t_out.setData(self._tempo_ms, saida[-n_tempo:])
        self.f_in.setData(*self._fft_in.calcular(entrada, fs, limite))
        self.f_out.setData(*self._fft_out.calcular(saida, fs, limite))

    def limpar(self):
        for curva in (self.t_in, self.t_out, self.f_in, self.f_out):
            curva.setData([], [])