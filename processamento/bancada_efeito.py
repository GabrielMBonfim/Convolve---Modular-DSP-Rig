# Bancada de testes em tempo real estilo "Pedaleira" no terminal

import sounddevice as sd
import numpy as np
import time
import sys
import os
import subprocess
import msvcrt

# volta um nível (de processamento/ para a raiz do projeto)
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

CORES_CATEGORIA = {
    "Saturação":  AMARELO,
    "Modulação":  MAGENTA,
    "Dinâmica":   AZUL,
    "Filtro":     VERDE,
    "Tempo":      CIANO,
    "Espaço":     CIANO,
    "Neural/IR":  VERMELHO,
    "Utilitário": BRANCO,
}


def obter_periodo_pedal(efeito):
    """Retorna o período em segundos se o pedal tiver 'tempo' (ms) ou 'velocidade' (Hz)."""
    if "tempo" in efeito.parametros:
        return efeito.parametros["tempo"]["valor"] / 1000.0
    if "velocidade" in efeito.parametros:
        vel = efeito.parametros["velocidade"]["valor"]
        return 1.0 / vel if vel > 0 else None
    return None


def montar_linhas_pedal(efeito, numero_pedal, selecionado, indice_knob, agora):
    """Monta a lista de linhas de texto que formam a caixinha de um pedal."""
    largura = 26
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

    # 3. Knobs (mostra ms/Hz para parâmetros de tempo/velocidade e 0-10 para o resto)
    if not efeito.parametros:
        vazio = "(sem knobs)".center(largura)
        linhas.append(f"{cor_borda}{v}{RESET}{CINZA}{vazio}{RESET}{cor_borda}{v}{RESET}")
    else:
        for i, (chave, info) in enumerate(efeito.parametros.items()):
            faixa = info["max"] - info["min"]
            prop = (info["valor"] - info["min"]) / faixa if faixa > 0 else 0
            cheio = int(round(prop * 10))
            barra = "█" * cheio + "─" * (10 - cheio)

            em_foco = selecionado and (i == indice_knob)
            seta = "►" if em_foco else " "
            cor_knob = AMARELO if em_foco else BRANCO

            if info["unidade"] == "ms":
                texto_val = f"{info['valor']:>5.0f}ms"
            elif info["unidade"] == "Hz":
                texto_val = f"{info['valor']:>5.1f}Hz"
            else:
                texto_val = f"{prop * 10.0:>4.1f}/10"

            texto_nome = f" {seta}{chave[:14]:<14} {texto_val}"
            texto_nome = texto_nome[:largura].ljust(largura)
            texto_barra = f"   [{barra}]".ljust(largura)

            linhas.append(f"{cor_borda}{v}{RESET}{cor_knob}{texto_nome}{RESET}{cor_borda}{v}{RESET}")
            linhas.append(f"{cor_borda}{v}{RESET}{cor_knob}{texto_barra}{RESET}{cor_borda}{v}{RESET}")

    # 4. LED ON/OFF + LED de Tempo piscante (se o pedal tiver tempo/velocidade)
    linhas.append(f"{cor_borda}{v}{' ' * largura}{v}{RESET}")
    if efeito.ativo:
        led_texto = f"{VERMELHO}●{RESET} {VERDE}ON {RESET}"
    else:
        led_texto = f"{CINZA}○ OFF{RESET}"

    periodo = obter_periodo_pedal(efeito)
    if periodo is not None:
        # Pisca aceso nos primeiros 25% de cada batida
        piscando = efeito.ativo and ((agora % periodo) < (periodo * 0.25))
        led_tempo = f"{CIANO}●{RESET}" if piscando else f"{CINZA}○{RESET}"
        conteudo_led = f"{led_texto}  {led_tempo}"
        largura_visivel = 8
    else:
        conteudo_led = led_texto
        largura_visivel = 5

    esp_e = (largura - largura_visivel) // 2
    esp_d = largura - largura_visivel - esp_e
    linhas.append(f"{cor_borda}{v}{RESET}{' ' * esp_e}{conteudo_led}{' ' * esp_d}{cor_borda}{v}{RESET}")
    linhas.append(f"{cor_borda}{c_inf_e}{h * largura}{c_inf_d}{RESET}")

    return linhas


def desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out, limpar=False):
    """Desenha todos os pedais lado a lado no terminal sem flicker."""
    if limpar:
        os.system('cls')
    else:
        # Move o cursor para o topo sem apagar a tela inteira (evita piscar)
        sys.stdout.write('\033[H')

    agora = time.time()
    saida = []
    saida.append("=" * 84)
    saida.append(f" CONVOLVE PEDALBOARD  |  Latência: {lat_in:.1f}ms (in) / {lat_out:.1f}ms (out)   ")
    saida.append("=" * 84)
    saida.append("")

    caixas = []
    for i, pedal in enumerate(efeitos):
        selecionado = (i == idx_pedal)
        caixas.append(montar_linhas_pedal(pedal, i + 1, selecionado, idx_knob, agora))

    altura_max = max(len(c) for c in caixas)
    for caixa in caixas:
        while len(caixa) < altura_max:
            caixa.insert(-3, caixa[-3])

    por_linha = 3
    for inicio in range(0, len(caixas), por_linha):
        grupo = caixas[inicio:inicio + por_linha]
        for linha_idx in range(altura_max):
            separador = f"{CINZA}──{RESET}" if linha_idx == altura_max // 2 else "  "
            saida.append(" " + separador.join(c[linha_idx] for c in grupo))
        saida.append("")

    saida.append("-" * 84)
    saida.append(" [1-0] Selecionar/Ligar  |  [W/S] Selecionar knob  |  [A/D] Diminuir/Aumentar")
    saida.append(" [Espaço] Liga/Desliga   |  [T] Tap Tempo          |  [R] Reset   |  [Q] Sair")
    saida.append("-" * 84)

    sys.stdout.write("\n".join(saida) + "\n")
    sys.stdout.flush()


def testar_efeito(efeitos, taxa_amostragem=44100, tamanho_buffer=512):
    """Abre o áudio em tempo real aplicando um pedal ou uma lista de pedais em cadeia."""
    subprocess.run("", shell=True)  # habilita cores ANSI no Windows

    if not isinstance(efeitos, list):
        efeitos = [efeitos]

    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    canais = 2

    def callback(indata, outdata, frames, time_info, status):
        if status:
            print(status)

        sinal = indata[:, 1]
        for pedal in efeitos:
            sinal = pedal.executar(sinal)

        sinal = np.clip(sinal, -1.0, 1.0)
        outdata[:, 0] = sinal
        outdata[:, 1] = sinal

    idx_pedal = 0
    idx_knob = 0
    taps = []  # guarda os instantes dos últimos cliques em [T] para o Tap Tempo

    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem,
                   blocksize=tamanho_buffer, channels=canais,
                   callback=callback, latency=0.01) as stream:

        lat_in = stream.latency[0] * 1000
        lat_out = stream.latency[1] * 1000

        desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out, limpar=True)

        while True:
            if msvcrt.kbhit():
                tecla = msvcrt.getch().lower()
                pedal_atual = efeitos[idx_pedal]
                chaves = list(pedal_atual.parametros.keys())

                if tecla == b'q':
                    print("\nEncerrando bancada de testes...")
                    break

                elif tecla in (b'1', b'2', b'3', b'4', b'5', b'6', b'7', b'8', b'9', b'0'):
                    num = int(tecla.decode())
                    novo_idx = 9 if num == 0 else num - 1
                    if novo_idx < len(efeitos):
                        if novo_idx == idx_pedal:
                            pedal_atual.ativo = not pedal_atual.ativo
                            if not pedal_atual.ativo:
                                pedal_atual.resetar()
                        else:
                            idx_pedal = novo_idx
                            idx_knob = 0
                            taps.clear()

                elif tecla == b' ':
                    pedal_atual.ativo = not pedal_atual.ativo
                    if not pedal_atual.ativo:
                        pedal_atual.resetar()

                elif tecla == b'r':
                    pedal_atual.resetar()

                elif tecla == b't':  # Tap Tempo
                    agora = time.time()
                    # Se demorou mais de 2s desde o último toque, começa uma nova contagem
                    if taps and (agora - taps[-1]) > 2.0:
                        taps.clear()
                    taps.append(agora)
                    if len(taps) > 4:
                        taps.pop(0)  # faz média dos últimos 3 intervalos

                    if len(taps) >= 2:
                        intervalos = [taps[i] - taps[i - 1] for i in range(1, len(taps))]
                        media_seg = sum(intervalos) / len(intervalos)
                        if "tempo" in pedal_atual.parametros:
                            pedal_atual.definir_parametro("tempo", round(media_seg * 1000.0, 1))
                        elif "velocidade" in pedal_atual.parametros:
                            pedal_atual.definir_parametro("velocidade", round(1.0 / media_seg, 2))

                elif len(chaves) > 0:
                    if tecla == b'w':
                        idx_knob = (idx_knob - 1) % len(chaves)
                    elif tecla == b's':
                        idx_knob = (idx_knob + 1) % len(chaves)
                    elif tecla in (b'd', b'+'):
                        chave = chaves[idx_knob]
                        info = pedal_atual.parametros[chave]
                        novo_valor = round(info["valor"] + info["passo"], 4)
                        pedal_atual.definir_parametro(chave, novo_valor)
                    elif tecla in (b'a', b'-'):
                        chave = chaves[idx_knob]
                        info = pedal_atual.parametros[chave]
                        novo_valor = round(info["valor"] - info["passo"], 4)
                        pedal_atual.definir_parametro(chave, novo_valor)

            # Atualiza a tela a cada ~50ms para o LED de tempo piscar no ritmo
            desenhar_pedalboard(efeitos, idx_pedal, idx_knob, lat_in, lat_out, limpar=False)
            time.sleep(0.05)