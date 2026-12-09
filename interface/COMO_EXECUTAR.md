# Interface gráfica

Na pasta principal do projeto, no Windows:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main_principal.py
```

Se o ambiente virtual já existir, pule o primeiro comando.

Selecione a entrada, o canal da guitarra e a saída na janela inicial. A listagem usa a função original do motor de áudio. Windows WDM-KS continua como padrão (44100 Hz). Se não funcionar, tente Windows WASAPI, 48000 Hz e Canal 1. Também é possível escolher outras APIs disponíveis e trocar entre 44100 e 48000 Hz. Use fones para evitar microfonia. A aba Afinador usa o algoritmo original do grupo, sem alterações. A aba Pedaleira utiliza a CadeiaSinal e os efeitos do grupo. Escolha um efeito na lista e clique em Adicionar pedal. Os controles do cartão mudam os parâmetros reais do efeito. Use as setas para mudar a ordem, Trocar ou + Antes para usar o efeito selecionado na lista, e Excluir para remover. O botão Carregar IR permite escolher outro arquivo WAV de resposta ao impulso.

Os ganhos IN e OUT são em dB. O monitor mostra a entrada e a saída da cadeia completa ou do pedal escolhido. Na aba Afinador, o sinal é analisado antes dos efeitos; desmarque a opção de silenciar para ouvir o áudio limpo. Ao parar ou trocar o dispositivo, a configuração dos pedais é mantida. NAM continua indisponível enquanto o módulo do grupo estiver desativado.

Use volume baixo e fones. A latência mostrada é a estimativa do stream, não uma medição física de ida e volta.

O modo terminal original continua disponível:

```powershell
.\venv\Scripts\python.exe audio/motor_audio.py
```
