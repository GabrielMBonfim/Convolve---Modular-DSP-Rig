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

## Novos controles

- Buffer: escolha 128, 256, 512 ou 1024 amostras na configuração de áudio. Se houver cortes, aumente o buffer. O padrão continua 512.
- IN/OUT: medidores de pico em dBFS. CLIP acende por meio segundo quando o sinal atinge o limite digital (OUT considera o sinal antes do limitador final; não detecta toda saturação interna dos pedais).
- Bypass geral: ignora a cadeia de efeitos, mas mantém os ganhos IN e OUT. Não altera o estado individual dos pedais.
- Restaurar parâmetros: recria o pedal com os valores originais e limpa sua memória, mantendo ON/OFF.
- Salvar/Carregar preset: guarda a ordem, os parâmetros, ON/OFF, bypass e ganhos em JSON. Não altera a API de áudio. Os IRs internos usam caminhos relativos ao projeto; os externos precisam continuar disponíveis no caminho salvo.
- Mini gráficos: mostra os espectros de entrada (azul) e saída (dourado) de cada pedal. Desative se o computador estiver sobrecarregado. Durante bypass geral ou afinação, a cadeia não é processada.
- Espectro completo: mostra até metade da taxa de amostragem; desmarcado limita a 5 kHz.
- Gravar áudio: guarda até 60 segundos do canal selecionado e da saída real do programa, inclusive silêncio do afinador ou bypass, se estiverem ativos. Pare e clique em Exportar WAV. Ex.: `teste_entrada.wav` e `teste_saida.wav`, mono, 16 bits, na taxa selecionada. Parar ou reconfigurar o áudio encerra a gravação. Arquivos não são gravados automaticamente.
- Desempenho: CPU estimada pelo PortAudio, duração do último callback em relação ao tempo disponível por bloco, avisos do driver e blocos silenciados durante edições da cadeia. Não equivale à latência física de ida e volta.

Ao cancelar a reconfiguração de áudio, o programa tenta reabrir os dispositivos anteriores se o stream estava ativo. Se o dispositivo não estiver mais disponível, será preciso selecioná-lo novamente.
