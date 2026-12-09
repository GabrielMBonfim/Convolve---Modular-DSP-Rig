# Bancada de testes em tempo real estilo "Pedaleira" no terminal

import sounddevice as sd
import numpy as np
import time
import sys
import os
import shutil
import subprocess
import msvcrt

# volta um nível (de processamento/ para a raiz do projeto)
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from audio.motor_audio import selecionar_dispositivo
from processamento.efeitos.efeito_base import EfeitoBase

# Importa o afinador já pronto (tenta nas pastas comuns do projeto)
try:
    from processamento.afinador import Afinador
except ImportError:
    try:
        from analise.afinador import Afinador
    except ImportError:
        from afinador import Afinador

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

    if selecionado:
        c_sup_e, c_sup_d, h, v, c_inf_e, c_inf_d = "╔", "╗", "═", "║", "╚", "╝"
    else:
        c_sup_e, c_sup_d, h, v, c_inf_e, c_inf_d = "┌", "┐", "─", "│", "└", "┘"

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

    # 3. Knobs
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

    # 4. LED ON/OFF + LED de Tempo piscante
    linhas.append(f"{cor_borda}{v}{' ' * largura}{v}{RESET}")
    if efeito.ativo:
        led_texto = f"{VERMELHO}●{RESET} {VERDE}ON {RESET}"
    else:
        led_texto = f"{CINZA}○ OFF{RESET}"

    periodo = obter_periodo_pedal(efeito)
    if periodo is not None:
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


def desenhar_pedalboard(efeitos, idx_pedal, idx_knob):
    """Desenha os pedais ajustados ao tamanho exato do terminal (nunca rola a tela)."""
    term = shutil.get_terminal_size((100, 30))
    largura_term = term.columns
    altura_term = term.lines
    agora = time.time()

    # Cada caixa tem 28 colunas de largura (26 internas + 2 bordas) + 2 de separador
    por_linha = max(1, (largura_term - 2) // 30)

    # Monta todas as caixas e iguala a altura
    caixas = [
        montar_linhas_pedal(pedal, i + 1, i == idx_pedal, idx_knob, agora)
        for i, pedal in enumerate(efeitos)
    ]
    altura_caixa = max(len(c) for c in caixas)
    for caixa in caixas:
        while len(caixa) < altura_caixa:
            caixa.insert(-3, caixa[-3])

    # Agrupa em fileiras
    fileiras = [caixas[i:i + por_linha] for i in range(0, len(caixas), por_linha)]
    fileira_selecionada = idx_pedal // por_linha

    # Calcula quantas fileiras cabem sem estourar a altura do terminal
    # Cabeçalho (4 linhas) + Rodapé (4 linhas) = 8 linhas fixas
    espaco_pedais = max(altura_caixa + 1, altura_term - 9)
    fileiras_por_pagina = max(1, espaco_pedais // (altura_caixa + 1))

    total_paginas = (len(fileiras) + fileiras_por_pagina - 1) // fileiras_por_pagina
    pagina_atual = fileira_selecionada // fileiras_por_pagina
    ini_fil = pagina_atual * fileiras_por_pagina
    fim_fil = ini_fil + fileiras_por_pagina
    fileiras_visiveis = fileiras[ini_fil:fim_fil]

    largura_barra = min(max(60, largura_term - 2), 96)
    info_pag = f"  |  Pág {pagina_atual + 1}/{total_paginas}" if total_paginas > 1 else ""

    saida = [
        "=" * largura_barra,
        f" CONVOLVE PEDALBOARD            {info_pag}",
        "=" * largura_barra,
        "",
    ]

    for grupo in fileiras_visiveis:
        for linha_idx in range(altura_caixa):
            separador = f"{CINZA}──{RESET}" if linha_idx == altura_caixa // 2 else "  "
            saida.append(" " + separador.join(c[linha_idx] for c in grupo))
        saida.append("")

    saida.append("-" * largura_barra)
    saida.append(" [1-0] Selecionar/Ligar  |  [W/S] Knob  |  [A/D] Ajustar")
    saida.append(f" [Espaço] Liga/Desliga   |  [T] Tap     |  [R] Reset  |  {CIANO}[F] Afinador{RESET}  |  [Q] Sair")
    saida.append("-" * largura_barra)

    # Garante que nunca imprima mais linhas que a altura do terminal
    saida = saida[:max(1, altura_term - 1)]

    # \033[H volta ao topo; \033[K limpa o resto de cada linha; \033[J limpa sobras abaixo
    conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
    sys.stdout.write(conteudo)
    sys.stdout.flush()


def testar_efeito(efeitos, taxa_amostragem=44100, tamanho_buffer=512):
    """Abre o áudio em tempo real aplicando um pedal ou uma lista de pedais em cadeia."""
    subprocess.run("", shell=True)  # habilita cores ANSI no Windows

    if not isinstance(efeitos, list):
        efeitos = [efeitos]

    id_entrada = selecionar_dispositivo('entrada')
    id_saida = selecionar_dispositivo('saida')
    canais = 2

    afinador = Afinador(taxa_amostragem=taxa_amostragem)
    afinador.desativar()  # garante que começa na pedaleira

    def callback(indata, outdata, frames, time_info, status):
        if status:
            pass  # evita print no meio da interface do terminal

        sinal = indata[:, 1]

        # Quando o afinador está ativo, capta o sinal puro (pré-efeitos)
        if afinador.ativo:
            sinal_out = afinador.processar_audio(sinal)
            outdata[:, 0] = sinal_out
            outdata[:, 1] = sinal_out
            return

        for pedal in efeitos:
            sinal = pedal.executar(sinal)

        sinal = np.clip(sinal, -1.0, 1.0)
        outdata[:, 0] = sinal
        outdata[:, 1] = sinal

    idx_pedal = 0
    idx_knob = 0
    taps = []
    ultimo_tamanho = shutil.get_terminal_size((100, 30))

    with sd.Stream(device=(id_entrada, id_saida), samplerate=taxa_amostragem,
                   blocksize=tamanho_buffer, channels=canais,
                   callback=callback, latency=0.01) as stream:

        lat_in = stream.latency[0] * 1000
        lat_out = stream.latency[1] * 1000

        # Entra na tela alternativa e esconde o cursor (sem rolagem nem sujeira no histórico)
        sys.stdout.write('\033[?1049h\033[?25l')
        sys.stdout.flush()

        try:
            desenhar_pedalboard(efeitos, idx_pedal, idx_knob)

            while True:
                precisa_redesenhar = False

                if msvcrt.kbhit():
                    tecla = msvcrt.getch()
                    # Ignora teclas especiais de 2 bytes (setas, F1-F12, Delete) para não complicar o if
                    if tecla in (b'\x00', b'\xe0'):
                        msvcrt.getch()
                        continue

                    precisa_redesenhar = True
                    tecla = tecla.lower()

                    # --- CONTROLES NO MODO AFINADOR ---
                    if afinador.ativo:
                        if tecla == b'q':
                            break
                        elif tecla in (b'f', b' ', b'\x1b'):
                            # Sai do afinador e volta para a pedaleira
                            afinador.desativar()
                        elif tecla == b'm':
                            # Alterna entre afinar mudo (palco) ou ouvindo a guitarra limpa
                            afinador.alternar_mudo()

                    # --- CONTROLES NO MODO PEDALEIRA ---
                    else:
                        pedal_atual = efeitos[idx_pedal]
                        chaves = list(pedal_atual.parametros.keys())

                        if tecla == b'q':
                            break

                        elif tecla == b'f':
                            # Entra no afinador (limpa buffers dos pedais para não sobrar cauda ao voltar)
                            for p in efeitos:
                                p.resetar()
                            afinador.ativar()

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

                        elif tecla == b't':
                            agora = time.time()
                            if taps and (agora - taps[-1]) > 2.0:
                                taps.clear()
                            taps.append(agora)
                            if len(taps) > 4:
                                taps.pop(0)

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

                # Redesenha se a janela foi redimensionada
                tamanho_atual = shutil.get_terminal_size((100, 30))
                if tamanho_atual != ultimo_tamanho:
                    ultimo_tamanho = tamanho_atual
                    precisa_redesenhar = True

                # Atualização da tela conforme o modo ativo (Afinador ou Pedaleira)
                if afinador.ativo:
                    afinador.atualizar_tela(lat_in=lat_in, lat_out=lat_out)
                else:
                    # Redesenha continuamente apenas se houver algum pedal com LED de tempo ativo
                    tem_led_ativo = any(p.ativo and obter_periodo_pedal(p) is not None for p in efeitos)

                    if precisa_redesenhar or tem_led_ativo:
                        desenhar_pedalboard(efeitos, idx_pedal, idx_knob)

                time.sleep(0.05)

        finally:
            # Restaura o cursor e volta para a tela normal do terminal
            sys.stdout.write('\033[?25h\033[?1049l')
            sys.stdout.flush()
            print("Bancada de testes encerrada.")


if __name__ == "__main__": # garante que o menu só rode quando executar diretamente
    from processamento.efeitos.saturacao import Overdrive
    from processamento.efeitos.gabinete import SimuladorGabinete
    from processamento.efeitos.espaco import Reverb

    # busca o primeiro arquivo .wav de gabinete na pasta de IRs
    pasta_raiz = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    pasta_irs = os.path.join(pasta_raiz, "recursos_arq_ext", "respostas_impulso")

    caminho_ir = None
    if os.path.isdir(pasta_irs):
        for raiz, _, arquivos in os.walk(pasta_irs):
            for arq in sorted(arquivos):
                if arq.lower().endswith(".wav"):
                    caminho_ir = os.path.join(raiz, arq)
                    break
            if caminho_ir:
                break

    overdrive = Overdrive()
    reverb = Reverb()

    # monta a cadeia na ordem: Drive -> Gabinete -> Reverb
    cadeia = [overdrive]
    if caminho_ir:
        cab = SimuladorGabinete(caminho_ir)
        cadeia.append(cab)
    else:
        print(f"Aviso: nenhum .wav encontrado em {pasta_irs} (rodando sem gabinete).")
    cadeia.append(reverb)

    testar_efeito(cadeia)