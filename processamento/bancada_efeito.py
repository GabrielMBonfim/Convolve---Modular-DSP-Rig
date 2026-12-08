# Bancada de testes em tempo real estilo "Pedaleira" no terminal

'''
    Este arquivo serve como um "laboratório" visual.
    Aceita um único pedal ou uma lista de pedais em cadeia (que herdem de EfeitoBase),
    desenha cada um como uma caixinha colorida com LED e permite ajustar tudo pelo teclado.
'''

import sounddevice as sd
import numpy as np
import time
import sys
import os
import subprocess
import msvcrt       # para ler teclas sem pausar o programa

# volta dois níveis (de processamento/efeitos/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from audio.motor_audio import selecionar_dispositivo
from processamento.efeitos.efeito_base import EfeitoBase

# Códigos de cores ANSI para o terminal
VERDE    = '\033[92m'
AMARELO  = '\033[93m'
VERMELHO = '\033[91m'
AZUL     = '\033[94m'
MAGENTA  = '\033[95m'
CIANO    = '\033[96m'
CINZA    = '\033[90m'
BRANCO   = '\033[97m'
RESET    = '\033[0m'

# Cor da caixinha de acordo com a categoria do pedal
CORES_CATEGORIA = {
    "Saturação": AMARELO,
    "Modulação": MAGENTA,
    "Dinâmica":  AZUL,
    "Filtro":    VERDE,
    "Tempo":     CIANO,
    "Espaço":    CIANO,
    "Neural/IR": VERMELHO,
    "Utilitário": BRANCO,
}


def montar_linhas_pedal(efeito, numero_pedal, selecionado, indice_knob):
    """Monta a lista de linhas de texto que formam a caixinha de um pedal."""
    largura = 26  # largura interna da caixinha
    cor = CORES_CATEGORIA.get(efeito.categoria, BRANCO)

    # Estilo da borda: dupla se selecionado, fina se não selecionado
    if selecionado:
        c_sup_e, c_sup_d, h, v, c_inf_e, c_inf_d = "╔", "╗", "═", "║", "╚", "╝"
    else:
        c_sup_e, c_sup_d, h, v, c_inf_e, c_inf_d = "┌", "┐", "─", "│", "└", "┘"

    # Cor da borda: cor do pedal se ativo, cinza se em bypass
    cor_borda = cor if efeito.ativo else CINZA

    linhas = []

    # 1. Topo da caixinha com o número do atalho [1], [2]...
    rotulo_num = f"[{numero_pedal % 10}]"
    topo = f"{c_sup_e}{h}{rotulo_num}{h * (largura - len(rotulo_num) - 1)}{c_sup_d}"
    linhas.append(f"{cor_borda}{topo}{RESET}")

    # 2. Nome e categoria do pedal
    nome_fmt = efeito.nome[:largura - 2].center(largura)
    cat_fmt = f"({efeito.categoria[:largura - 4]})".center(largura)
    linhas.append(f"{cor_borda}{v}{RESET}{cor}{nome_fmt}{RESET}{cor_borda}{v}{RESET}")
    linhas.append(f"{cor_borda}{v}{RESET}{CINZA}{cat_fmt}{RESET}{cor_borda}{v}{RESET}")
    linhas.append(f"{cor_borda}{v}{h * largura}{v}{RESET}")

    # 3. Knobs (parâmetros) do pedal na escala visual 0.0 a 10.0
    if not efeito.parametros:
        vazio = "(sem knobs)".center(largura)
        linhas.append(f"{cor_borda}{v}{RESET}{CINZA}{vazio}{RESET}{cor_borda}{v}{RESET}")
    else:
        for i, (chave, info) in enumerate(efeito.parametros.items()):
            faixa = info["max"] - info["min"]
            prop = (info["valor"] - info["min"]) / faixa if faixa > 0 else 0
            cheio = int(round(prop * 10))
            barra = "█" * cheio + "─" * (10 - cheio)

            # Converte a posição atual do parâmetro para a escala 0.0 - 10.0
            valor_0_10 = prop * 10.0

            em_foco = selecionado and (i == indice_knob)
            seta = "►" if em_foco else " "
            cor_knob = AMARELO if em_foco else BRANCO

            texto_nome = f" {seta}{chave[:14]:<14} {valor_0_10:>4.1f}/10"
            texto_nome = texto_nome[:largura].ljust(largura)
            texto_barra = f"   [{barra}]".ljust(largura)

            linhas.append(f"{cor_borda}{v}{RESET}{cor_knob}{texto_nome}{RESET}{cor_borda}{v}{RESET}")
            linhas.append(f"{cor_borda}{v}{RESET}{cor_knob}{texto_barra}{RESET}{cor_borda}{v}{RESET}")

    # 4. LED ON/OFF embaixo (no lugar do footswitch) e base da caixinha
    linhas.append(f"{cor_borda}{v}{' ' * largura}{v}{RESET}")
    if efeito.ativo:
        led_texto = f"{VERMELHO}●{RESET} {VERDE}ON {RESET}"
    else:
        led_texto = f"{CINZA}○ OFF{RESET}"
    esp_e = (largura - 5) // 2
    esp_d = largura - 5 - esp_e
    linhas.append(f"{cor_borda}{v}{RESET}{' ' * esp_e}{led_texto}{' ' * esp_d}{cor_borda}{v}{RESET}")
    linhas.append(f"{cor_borda}{c_inf_e}{h * largura}{c_inf_d}{RESET}")

    return linhas


def desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out):
    """Desenha todos os pedais lado a lado no terminal."""
    os.system('cls')

    print("=" * 84)
    print(f" CONVOLVE PEDALBOARD  |  Latência: {lat_in:.1f}ms (in) / {lat_out:.1f}ms (out)")
    print("=" * 84)
    print()

    # Gera as caixinhas de cada pedal
    caixas = []
    for i, pedal in enumerate(efeitos):
        selecionado = (i == idx_pedal)
        caixas.append(montar_linhas_pedal(pedal, i + 1, selecionado, idx_knob))

    # Iguala a altura das caixinhas caso um pedal tenha mais knobs que o outro
    altura_max = max(len(c) for c in caixas)
    largura_vazia = " " * 28
    for caixa in caixas:
        while len(caixa) < altura_max:
            # insere espaço antes da base para manter o footswitch alinhado embaixo
            caixa.insert(-3, caixa[-3])

    # Imprime de 3 em 3 pedais lado a lado (para caber bem no terminal)
    por_linha = 3
    for inicio in range(0, len(caixas), por_linha):
        grupo = caixas[inicio:inicio + por_linha]
        for linha_idx in range(altura_max):
            # desenha um "cabo" (──) ligando um pedal no outro na altura do meio
            separador = f"{CINZA}──{RESET}" if linha_idx == altura_max // 2 else "  "
            print(" " + separador.join(c[linha_idx] for c in grupo))
        print()

    print("-" * 84)
    print(" [1-0] Selecionar pedal  |  [W/S] Selecionar knob  |  [A/D] Diminuir/Aumentar")
    print(" [Espaço] Liga/Desliga   |  [R] Resetar memória    |  [Q] Sair")
    print("-" * 84)


def testar_efeito(efeitos, taxa_amostragem=44100, tamanho_buffer=512):
    """Abre o áudio em tempo real aplicando um pedal ou uma lista de pedais em cadeia."""
    subprocess.run("", shell=True)  # habilita cores ANSI no Windows

    # Se o usuário passar só 1 pedal, coloca dentro de uma lista para unificar a lógica
    if not isinstance(efeitos, list):
        efeitos = [efeitos]

    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    canais = 2

    def callback(indata, outdata, frames, time_info, status):
        if status:
            print(status)

        sinal = indata[:, 1]  # canal direito da MK-300 (mono)

        # passa o áudio em série por todos os pedais da cadeia
        for pedal in efeitos:
            sinal = pedal.executar(sinal)

        # trava de segurança para proteger caixa de som e ouvidos
        sinal = np.clip(sinal, -1.0, 1.0)

        outdata[:, 0] = sinal
        outdata[:, 1] = sinal

    idx_pedal = 0
    idx_knob = 0

    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem,
                   blocksize=tamanho_buffer, channels=canais,
                   callback=callback, latency=0.01) as stream:

        lat_in = stream.latency[0] * 1000
        lat_out = stream.latency[1] * 1000

        desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out)

        while True:
            if msvcrt.kbhit():
                tecla = msvcrt.getch().lower()
                pedal_atual = efeitos[idx_pedal]
                chaves = list(pedal_atual.parametros.keys())

                if tecla == b'q':
                    print("\nEncerrando bancada de testes...")
                    break

                # Teclas numéricas 1..9 e 0 (para o 10º pedal)
                elif tecla in (b'1', b'2', b'3', b'4', b'5', b'6', b'7', b'8', b'9', b'0'):
                    num = int(tecla.decode())
                    novo_idx = 9 if num == 0 else num - 1
                    if novo_idx < len(efeitos):
                        idx_pedal = novo_idx
                        idx_knob = 0  # volta para o primeiro knob do pedal escolhido

                elif tecla == b' ':  # liga/desliga o pedal selecionado
                    pedal_atual.ativo = not pedal_atual.ativo
                    if not pedal_atual.ativo:
                        pedal_atual.resetar()

                elif tecla == b'r':  # reseta memória do pedal selecionado
                    pedal_atual.resetar()

                elif len(chaves) > 0:
                    if tecla == b'w':           # knob anterior (sobe)
                        idx_knob = (idx_knob - 1) % len(chaves)

                    elif tecla == b's':         # próximo knob (desce)
                        idx_knob = (idx_knob + 1) % len(chaves)

                    elif tecla in (b'd', b'+'): # aumenta o valor do knob (direita)
                        chave = chaves[idx_knob]
                        info = pedal_atual.parametros[chave]
                        novo_valor = round(info["valor"] + info["passo"], 4)
                        pedal_atual.definir_parametro(chave, novo_valor)

                    elif tecla in (b'a', b'-'): # diminui o valor do knob (esquerda)
                        chave = chaves[idx_knob]
                        info = pedal_atual.parametros[chave]
                        novo_valor = round(info["valor"] - info["passo"], 4)
                        pedal_atual.definir_parametro(chave, novo_valor)

                desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out)

            time.sleep(0.05)


# --- TESTE RÁPIDO DA PEDALEIRA COM 2 PEDAIS ---
if __name__ == "__main__":
    class PedalVolumeTeste(EfeitoBase):
        def __init__(self, nome="Boost", categoria="Utilitário"):
            super().__init__(nome, categoria)
            self.parametros = {
                "volume": {"valor": 1.0, "min": 0.0, "max": 2.0, "passo": 0.1, "unidade": "x"},
                "ganho":  {"valor": 1.0, "min": 0.5, "max": 3.0, "passo": 0.1, "unidade": "x"},
            }

        def processar(self, bloco):
            vol = self.parametros["volume"]["valor"]
            gan = self.parametros["ganho"]["valor"]
            return bloco * vol * gan

    p1 = PedalVolumeTeste("Boost Limpo", "Saturação")
    p2 = PedalVolumeTeste("Master Out", "Dinâmica")

    testar_efeito([p1, p2])