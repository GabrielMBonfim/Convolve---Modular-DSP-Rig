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
from processamento.cadeia_sinal import (
    CadeiaSinal,
    CORES_CATEGORIA,
    descobrir_catalogo_efeitos,
    desenhar_editor_cadeia,
    desenhar_catalogo_efeitos,
)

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
    largura_barra = min(max(60, largura_term - 2), 96)

    # Caso a cadeia fique vazia após remover todos os pedais no editor
    if not efeitos:
        saida = [
            "=" * largura_barra,
            " CONVOLVE PEDALBOARD",
            "=" * largura_barra,
            "",
            f"{CINZA}{'Cadeia de sinal vazia (passando guitarra limpa).'.center(largura_barra)}{RESET}",
            f"{AMARELO}{'Aperte [E] para adicionar pedais na cadeia.'.center(largura_barra)}{RESET}",
            "",
            "-" * largura_barra,
            f" {AMARELO}[E] Editar Cadeia{RESET}  |  {CIANO}[F] Afinador{RESET}  |  [Q] Sair",
            "-" * largura_barra,
        ]
        saida = saida[:max(1, altura_term - 1)]
        conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
        sys.stdout.write(conteudo)
        sys.stdout.flush()
        return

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

    info_pag = f"  |  Pág {pagina_atual + 1}/{total_paginas}" if total_paginas > 1 else ""

    saida = [
        "=" * largura_barra,
        f" CONVOLVE PEDALBOARD{info_pag}",
        "=" * largura_barra,
        "",
    ]

    for grupo in fileiras_visiveis:
        for linha_idx in range(altura_caixa):
            separador = f"{CINZA}──{RESET}" if linha_idx == altura_caixa // 2 else "  "
            saida.append(" " + separador.join(c[linha_idx] for c in grupo))
        saida.append("")

    saida.append("-" * largura_barra)
    saida.append(f" [1-0] Selecionar/Ligar  |  [W/S] Knob  |  [A/D] Ajustar  |  {AMARELO}[E] Editar Cadeia{RESET}")
    saida.append(f" [Espaço] Liga/Desliga   |  [T] Tap     |  [R] Reset      |  {CIANO}[F] Afinador{RESET}  |  [Q] Sair")
    saida.append("-" * largura_barra)

    # Garante que nunca imprima mais linhas que a altura do terminal
    saida = saida[:max(1, altura_term - 1)]

    # \033[H volta ao topo; \033[K limpa o resto de cada linha; \033[J limpa sobras abaixo
    conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
    sys.stdout.write(conteudo)
    sys.stdout.flush()


def testar_efeito(efeitos, taxa_amostragem=44100, tamanho_buffer=512):
    """Abre o áudio em tempo real aplicando um pedal, uma lista ou uma CadeiaSinal."""
    subprocess.run("", shell=True)  # habilita cores ANSI no Windows

    cadeia = efeitos if isinstance(efeitos, CadeiaSinal) else CadeiaSinal(efeitos)

    # Carrega o catálogo de efeitos uma única vez antes de abrir o stream de áudio
    catalogo = descobrir_catalogo_efeitos()
    categorias_catalogo = ["Todos"] + list(dict.fromkeys(it["categoria"] for it in catalogo))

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

        sinal = cadeia.processar(sinal)
        outdata[:, 0] = sinal
        outdata[:, 1] = sinal

    # Estado da interface
    modo = "pedaleira"          # "pedaleira" | "afinador" | "editor" | "catalogo"
    idx_pedal = 0
    idx_knob = 0
    taps = []

    # Estado do editor de cadeia e do catálogo
    idx_editor = 0
    msg_editor = ""
    acao_catalogo = "adicionar"  # "trocar" | "adicionar" | "inserir"
    titulo_catalogo = ""
    idx_cat = 0
    idx_item_cat = 0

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
            desenhar_pedalboard(cadeia.efeitos, idx_pedal, idx_knob)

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
                    if modo == "afinador":
                        if tecla == b'q':
                            break
                        elif tecla in (b'f', b' ', b'\x1b'):
                            afinador.desativar()
                            modo = "pedaleira"
                        elif tecla == b'm':
                            afinador.alternar_mudo()

                    # --- CONTROLES NO MODO EDITOR DA CADEIA ---
                    elif modo == "editor":
                        msg_editor = ""
                        total_slots = len(cadeia) + 1  # pedais + slot [+ ADICIONAR]

                        if tecla == b'q':
                            break

                        elif tecla in (b'e', b'\x1b'):
                            # Volta para a pedaleira mantendo o foco no pedal selecionado
                            if len(cadeia) > 0:
                                idx_pedal = min(idx_editor, len(cadeia) - 1)
                            else:
                                idx_pedal = 0
                            idx_knob = 0
                            taps.clear()
                            modo = "pedaleira"

                        elif tecla == b'a':
                            idx_editor = (idx_editor - 1) % total_slots

                        elif tecla == b'd':
                            idx_editor = (idx_editor + 1) % total_slots

                        elif tecla in (b'j', b'<', b','):
                            if idx_editor < len(cadeia):
                                idx_editor = cadeia.mover(idx_editor, -1)

                        elif tecla in (b'l', b'>', b'.'):
                            if idx_editor < len(cadeia):
                                idx_editor = cadeia.mover(idx_editor, +1)

                        elif tecla in (b'x', b'\x08'):
                            if idx_editor < len(cadeia):
                                nome_rem = cadeia[idx_editor].nome
                                cadeia.remover(idx_editor)
                                # Mantém o cursor no mesmo índice (a cadeia anda para a esquerda)
                                idx_editor = min(idx_editor, len(cadeia))
                                msg_editor = f"Removido: {nome_rem}"

                        elif tecla in (b'n', b'+'):
                            if not catalogo:
                                msg_editor = "Nenhum efeito encontrado em processamento/efeitos/."
                            else:
                                acao_catalogo = "inserir" if idx_editor < len(cadeia) else "adicionar"
                                titulo_catalogo = (
                                    f"Inserir novo pedal na posição [{idx_editor + 1}]"
                                    if acao_catalogo == "inserir"
                                    else "Adicionar novo pedal no final da cadeia"
                                )
                                idx_cat = 0
                                idx_item_cat = 0
                                modo = "catalogo"

                        elif tecla in (b'\r', b' '):
                            if not catalogo:
                                msg_editor = "Nenhum efeito encontrado em processamento/efeitos/."
                            elif idx_editor < len(cadeia):
                                acao_catalogo = "trocar"
                                atual = cadeia[idx_editor]
                                titulo_catalogo = f"Trocar [{idx_editor + 1}] {atual.nome}"
                                idx_cat = 0
                                idx_item_cat = 0
                                modo = "catalogo"
                            else:
                                acao_catalogo = "adicionar"
                                titulo_catalogo = "Adicionar novo pedal no final da cadeia"
                                idx_cat = 0
                                idx_item_cat = 0
                                modo = "catalogo"

                    # --- CONTROLES NO MODO CATÁLOGO DE EFEITOS ---
                    elif modo == "catalogo":
                        cat_atual = categorias_catalogo[idx_cat]
                        itens_cat = (
                            catalogo
                            if cat_atual == "Todos"
                            else [it for it in catalogo if it["categoria"] == cat_atual]
                        )

                        if tecla == b'q':
                            break

                        elif tecla in (b'\x1b', b'e', b'\x08'):
                            modo = "editor"

                        elif tecla == b'a':
                            idx_cat = (idx_cat - 1) % len(categorias_catalogo)
                            idx_item_cat = 0

                        elif tecla == b'd':
                            idx_cat = (idx_cat + 1) % len(categorias_catalogo)
                            idx_item_cat = 0

                        elif tecla == b'w' and itens_cat:
                            idx_item_cat = (idx_item_cat - 1) % len(itens_cat)

                        elif tecla == b's' and itens_cat:
                            idx_item_cat = (idx_item_cat + 1) % len(itens_cat)

                        elif tecla in (b'\r', b' ') and itens_cat:
                            escolhido = itens_cat[idx_item_cat]
                            try:
                                novo_pedal = escolhido["criar"]()
                                if acao_catalogo == "trocar" and idx_editor < len(cadeia):
                                    cadeia.substituir(idx_editor, novo_pedal)
                                    msg_editor = f"Trocado por: {novo_pedal.nome}"
                                elif acao_catalogo == "inserir":
                                    idx_editor = cadeia.inserir(idx_editor, novo_pedal)
                                    msg_editor = f"Inserido: {novo_pedal.nome}"
                                else:
                                    idx_editor = cadeia.adicionar(novo_pedal)
                                    msg_editor = f"Adicionado: {novo_pedal.nome}"
                            except Exception as erro:
                                msg_editor = f"Erro ao carregar {escolhido['nome']}: {erro}"
                            modo = "editor"

                    # --- CONTROLES NO MODO PEDALEIRA ---
                    else:
                        if tecla == b'q':
                            break

                        elif tecla == b'f':
                            # Entra no afinador (limpa buffers dos pedais para não sobrar cauda ao voltar)
                            cadeia.resetar_todos()
                            afinador.ativar()
                            modo = "afinador"

                        elif tecla == b'e':
                            idx_editor = idx_pedal if len(cadeia) > 0 else 0
                            msg_editor = ""
                            modo = "editor"

                        elif len(cadeia) > 0:
                            pedal_atual = cadeia[idx_pedal]
                            chaves = list(pedal_atual.parametros.keys())

                            if tecla in (b'1', b'2', b'3', b'4', b'5', b'6', b'7', b'8', b'9', b'0'):
                                num = int(tecla.decode())
                                novo_idx = 9 if num == 0 else num - 1
                                if novo_idx < len(cadeia):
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

                # Atualização da tela conforme o modo ativo
                if modo == "afinador":
                    afinador.atualizar_tela(lat_in=lat_in, lat_out=lat_out)
                elif modo == "editor":
                    if precisa_redesenhar:
                        desenhar_editor_cadeia(cadeia, idx_editor, msg_editor)
                elif modo == "catalogo":
                    if precisa_redesenhar:
                        desenhar_catalogo_efeitos(
                            catalogo, categorias_catalogo, idx_cat, idx_item_cat, titulo_catalogo
                        )
                else:
                    # Redesenha continuamente apenas se houver algum pedal com LED de tempo ativo
                    tem_led_ativo = any(p.ativo and obter_periodo_pedal(p) is not None for p in cadeia.efeitos)

                    if precisa_redesenhar or tem_led_ativo:
                        desenhar_pedalboard(cadeia.efeitos, idx_pedal, idx_knob)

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