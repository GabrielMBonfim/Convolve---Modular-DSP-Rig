# Stream em tempo real (sounddevice) e monitor de latência

import sounddevice as sd
import numpy  # evita engasgos de importação


def selecionar_dispositivo(tipo, api_alvo="Windows WDM-KS"):
    """Lista e permite escolher um dispositivo de 'entrada' ou 'saida' filtrado por API."""
    chave_canal = 'max_input_channels' if tipo == 'entrada' else 'max_output_channels'
    opcoes = []

    for id_real, dev in enumerate(sd.query_devices()):
        nome_api = sd.query_hostapis(dev['hostapi'])['name']
        if nome_api == api_alvo and dev[chave_canal] > 0:
            opcoes.append((id_real, dev['name'], dev[chave_canal]))

    if not opcoes:
        raise RuntimeError(f"Nenhum dispositivo de {tipo} encontrado para {api_alvo}.")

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
costuma derrubar a latência total para abaixo de 15 ms.
'''

taxa_amostragem = 44100
tamanho_buffer = 512        # amostras testar 256
canais = 2                 # 

def callback(indata, outdata, frames, time, status):
    if status:
        print(status)
    outdata[:, 0] = indata[:, 1]
    outdata[:, 1] = indata[:, 1]
    
if __name__ == "__main__": # garante que o menu só rode quando você executar o motor_audio.py diretamente
    
    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    
    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem, 
                blocksize=tamanho_buffer, channels=canais, callback=callback, latency=0.01) as stream:
        print("Áudio rodando! Aperte Enter para sair...")
        print(f"Latência 0: {stream.latency[0]*1000:.2f}ms  e latencia 1: {stream.latency[1]*1000:.2f}ms") # mede a latencia de entrada e de saida
        input() # segura o programa aberto
    

