import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QWidget, QVBoxLayout


def espectro_db(sinal, fs):
    n = len(sinal)
    janela = np.hanning(n)
    f = np.fft.rfftfreq(n, 1 / fs)
    mag = np.abs(np.fft.rfft(sinal * janela)) / janela.sum()
    # Espectro unilateral, sem dobrar DC nem Nyquist.
    if n % 2 == 0:
        mag[1:-1] *= 2
    else:
        mag[1:] *= 2
    return f, 20 * np.log10(np.maximum(mag, 1e-6))


class MiniEspectro(QWidget):
    # Mantive o nome para não mexer no restante da interface.
    # Agora o cartão mostra comparação no tempo e na frequência.
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(6)

        self.tempo = pg.PlotWidget(title='Tempo IN / OUT')
        self.espectro = pg.PlotWidget(title='Espectro IN / OUT')
        for grafico in (self.tempo, self.espectro):
            grafico.setBackground('#14191e')
            grafico.showGrid(x=True, y=True, alpha=0.15)
            grafico.setMinimumHeight(104)
            layout.addWidget(grafico)

        self.tempo.setLabel('bottom', 'ms')
        self.tempo.setLabel('left', 'Amp.')
        self.tempo.setYRange(-1, 1)
        self.espectro.setLabel('bottom', 'Hz')
        self.espectro.setLabel('left', 'dB')
        self.espectro.setYRange(-100, 6)

        self.t_entrada = self.tempo.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.t_saida = self.tempo.plot(pen=pg.mkPen('#e2b96d', width=1))
        self.f_entrada = self.espectro.plot(pen=pg.mkPen('#80a9c4', width=1))
        self.f_saida = self.espectro.plot(pen=pg.mkPen('#e2b96d', width=1))

    def atualizar(self, entrada, saida, fs):
        if len(entrada) < 4 or len(saida) < 4:
            self.limpar()
            return

        n = min(len(entrada), len(saida), 4096)
        entrada = entrada[-n:]
        saida = saida[-n:]

        pico = max(1.0, float(np.max(np.abs(entrada))), float(np.max(np.abs(saida))))
        tempo_ms = np.arange(n) * 1000 / fs
        self.tempo.setYRange(-pico, pico, padding=0.02)
        self.tempo.setXRange(0, float(tempo_ms[-1]) if len(tempo_ms) else 1.0, padding=0)
        self.t_entrada.setData(tempo_ms, entrada)
        self.t_saida.setData(tempo_ms, saida)

        self.f_entrada.setData(*espectro_db(entrada, fs))
        self.f_saida.setData(*espectro_db(saida, fs))
        self.espectro.setXRange(0, fs / 2, padding=0)

    def limpar(self):
        for curva in (self.t_entrada, self.t_saida, self.f_entrada, self.f_saida):
            curva.setData([], [])


class GraficoSinal(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.espectro_completo = False
        self.tempo = pg.PlotWidget(title='Sinal no tempo')
        self.espectro = pg.PlotWidget(title='Espectro de magnitude')
        for grafico in (self.tempo, self.espectro):
            grafico.setBackground('#14191e')
            grafico.showGrid(x=True, y=True, alpha=0.15)
            grafico.addLegend(offset=(10, 10))
            grafico.setMinimumHeight(145)
            layout.addWidget(grafico)
        self.tempo.setLabel('bottom', 'Tempo', units='ms')
        self.tempo.setLabel('left', 'Amplitude')
        self.tempo.setYRange(-1, 1)
        self.espectro.setLabel('bottom', 'Frequência', units='Hz')
        self.espectro.setLabel('left', 'Magnitude', units='dBFS')
        self.espectro.setYRange(-100, 6)
        self.t_in = self.tempo.plot(pen=pg.mkPen('#80a9c4', width=1), name='Entrada')
        self.t_out = self.tempo.plot(pen=pg.mkPen('#e2b96d', width=1), name='Saída')
        self.f_in = self.espectro.plot(pen=pg.mkPen('#80a9c4', width=1), name='Entrada')
        self.f_out = self.espectro.plot(pen=pg.mkPen('#e2b96d', width=1), name='Saída')

    def atualizar(self, entrada, saida, fs):
        n = min(len(entrada), len(saida), 4096)
        if n < 4:
            self.limpar()
            return
        entrada = entrada[-n:]
        saida = saida[-n:]
        pico = max(1.0, float(np.max(np.abs(entrada))), float(np.max(np.abs(saida))))
        self.tempo.setYRange(-pico, pico, padding=0.02)
        t = np.arange(n) * 1000 / fs
        self.t_in.setData(t, entrada)
        self.t_out.setData(t, saida)
        for sinal, curva in [(entrada, self.f_in), (saida, self.f_out)]:
            curva.setData(*espectro_db(sinal, fs))
        limite = fs / 2 if self.espectro_completo else min(5000, fs / 2)
        self.espectro.setXRange(0, limite, padding=0)

    def limpar(self):
        for curva in (self.t_in, self.t_out, self.f_in, self.f_out):
            curva.setData([], [])
