# Stream em tempo real (sounddevice) e monitor de latência



import sounddevice as sd
import numpy as np  # evita engasgos de importação
import time
import sys
import os
import subprocess
import msvcrt       # para fechar o programa

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from processamento.afinador import estimar_frequencia_autocorrelacao, desenhar_afinador


def selecionar_dispositivo(tipo, api_alvo="Windows WDM-KS", apenas_listar=False):
    """Lista e permite escolher um dispositivo de 'entrada' ou 'saida' filtrado por API."""
    chave_canal = 'max_input_channels' if tipo == 'entrada' else 'max_output_channels'
    opcoes = []

    for id_real, dev in enumerate(sd.query_devices()):
        nome_api = sd.query_hostapis(dev['hostapi'])['name']
        if nome_api == api_alvo and dev[chave_canal] > 0:
            opcoes.append((id_real, dev['name'], dev[chave_canal]))

    if not opcoes:
        raise RuntimeError(f"Nenhum dispositivo de {tipo} encontrado para {api_alvo}.")

    # A interface precisa da lista, sem abrir o menu do terminal.
    if apenas_listar:
        return opcoes

    print(f"\n--- Selecione a {tipo.upper()} ({api_alvo}) ---")
    print(f"{'Opção':<6} | {'ID':<4} | {'Canais':<6} | {'Dispositivo'}")
    print("-" * 65)
    for idx, (id_real, nome, canais) in enumerate(opcoes, start=1):
        print(f"{idx:<6} | {id_real:<4} | {canais:<6} | {nome}")

    while True:
        escolha = input(f"\nDigite o número da opção de {tipo}: ")
        if escolha.isdigit() and 1 <= int(escolha) <= len(opcoes):
            id_escolhido = opcoes[int(escolha) - 1][0]
            return id_escolhido
        print("Opção inválida. Tente novamente.")

'''
usando Windows WDM-KS (Kernel Streaming). 
Ele conversa ainda mais direto com o hardware do que o WASAPI e 
derruba a latência total para abaixo de 15 ms.
'''

taxa_amostragem = 44100
tamanho_buffer = 512        # amostras testar 256
canais = 2                 # 
canal_entrada = 1          # canal 2 por padrão

buffer_afinador = np.zeros(4096)


''' - deixar o ponteiro suave 
Afinadores comerciais resolvem isso combinando dois filtros em cascata:
. Mediana: limpa erros e harmônicos perdidos.
. Média Móvel Exponencial (EMA — um filtro passa-baixas bem leve): faz o ponteiro deslizar até a 
nova posição em vez de pular seco, usando a fórmula:
[freq_suave = a * freq_nova + (1-a)*freq_suave]

'''
historico_freq = []
freq_suave = None


def callback(indata, outdata, frames, time, status):
    global buffer_afinador      # serve para alterar as variaveis globais
    
    if status:
        print(status)
    sinal = indata[:, canal_entrada]
    outdata[:] = sinal[:, None]
    
    #atualiza o buffer acumulador
    buffer_afinador = np.roll(buffer_afinador, -frames)
    buffer_afinador[-frames:] = sinal
    
    ''' #### Detalhe para fazer depois ####
    Detalhe de performance (só para você saber): O np.roll dentro do callback cria um array novo 
    na memória a cada bloco de 512 amostras. Para um buffer de 4096 amostras em Python isso é leve 
    e não vai te dar problema agora, mas se um dia quiser otimizar ainda mais, 
    dá para copiar in-place (buffer[:-frames] = buffer[frames:]).
    '''
    
    # obs, att a parte da tela aqui, faz o programa travar em algum momento
    # callback so mexe com o audio
    
    
    
    
if __name__ == "__main__": # garante que o menu só rode quando executar o motor_audio.py diretamente
    subprocess.run("", shell=True)  # habilita ANSI no Windows
    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    
    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem, 
                blocksize=tamanho_buffer, channels=canais, callback=callback, latency=0.01) as stream:
        print("Áudio rodando! Aperte Enter (ou 'q') para sair...")
        print(f"Latência 0: {stream.latency[0]*1000:.2f}ms  e latencia 1: {stream.latency[1]*1000:.2f}ms") # mede a latencia de entrada e de saida
        print("\n\n\n", flush=True)     # garante que as linhas já foram desenhadas
        

        while True:
            # Verifica se alguma tecla foi pressionada sem pausar o programa
            if msvcrt.kbhit():
                tecla = msvcrt.getch()
                if tecla in (b'\r', b'\n', b'q', b'Q'):  # Enter ou Q
                    print("\nEncerrando afinador...")
                    break
            
            # Faz uma cópia rápida do buffer para analisar fora da thread de áudio
            amostra = buffer_afinador.copy()
            freq = estimar_frequencia_autocorrelacao(amostra, taxa_amostragem)
    
            if freq is not None:
                historico_freq.append(freq)
                if len(historico_freq) > 5:     # mantem a lista em 5 freq
                    historico_freq.pop(0)
                    
                freq_mediana = np.median(historico_freq)    # calcula a mediana, evita erros de intrusos5
                
                # Se trocou de corda (salto > 5%), pula direto sem arrastar o ponteiro
                if freq_suave is None or abs(freq_mediana - freq_suave) / freq_suave > 0.05:
                    freq_suave = freq_mediana
                else:
                    alpha = 0.3  # 0.1 = ponteiro bem pesado/lento | 0.3 = mais arisco
                    freq_suave = alpha * freq_mediana + (1 - alpha) * freq_suave
    
                print(desenhar_afinador(freq_suave), end="", flush=True)
            else:
                historico_freq.clear()      # limpa lista 
                freq_suave = None
                print("\033[3A\r--- (silêncio)\033[K\n\r- [---------------|---------------] +\033[K\n\r\033[K\n", end="", flush=True)
            
            time.sleep(0.05)  # atualiza a tela 20 vezes por segundo

  
    
