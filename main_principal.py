 # Arquivo que inicia o programa (terminal hoje, interface depois)

import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from interface.configurar_audio import ConfigurarAudio
from interface.janela_principal import JanelaPrincipal


def main():
    app = QApplication(sys.argv)
    estilo = Path(__file__).parent / 'interface' / 'estilos.qss'
    app.setStyleSheet(estilo.read_text(encoding='utf-8'))

    # A janela principal só abre depois de selecionar os dispositivos.
    config = ConfigurarAudio()
    if not config.exec():
        return

    janela = JanelaPrincipal(config.stream, config.config)
    janela.show()
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
