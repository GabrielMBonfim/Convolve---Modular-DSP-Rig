# Interface gráfica

Na pasta principal do projeto, no Windows:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main_principal.py
```

Se o ambiente virtual já existir, pule o primeiro comando.

Selecione a entrada, o canal da guitarra e a saída na janela inicial. A listagem usa a função original do motor de áudio. Windows WDM-KS continua como padrão (44100 Hz). Se não funcionar, tente Windows WASAPI, 48000 Hz e Canal 1. Também é possível escolher outras APIs disponíveis e trocar entre 44100 e 48000 Hz. Use fones para evitar microfonia. A aba Afinador usa o algoritmo original do grupo, sem alterações. A aba Pedaleira ainda não aplica efeitos.

O modo terminal original continua disponível:

```powershell
.\venv\Scripts\python.exe audio/motor_audio.py
```
