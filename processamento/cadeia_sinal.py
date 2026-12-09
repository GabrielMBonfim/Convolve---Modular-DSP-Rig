
# Gerenciador dinâmico da cadeia de sinal, catálogo automático e telas de edição no terminal

# NOTA FUTURA — Modelos NAM (Neural Amp Modeler):
# Ainda não entrou na descoberta automática porque o `import nam` (ou a integração
# direta do modelo neural para amp/captura) ainda não deu certo / ficou pendente de
# ajuste e testes no ambiente.
# Ideia para testar depois: em vez de depender só de `import nam`, avaliar usar a
# biblioteca `pedalboard` (da Spotify) para rodar os modelos/processamento de forma
# mais estável e direta no fluxo de áudio, e então plugar a classe em EfeitoBase.

'''
MAPA DO ARQUIVO (como a cadeia de sinal está organizada):

1. Paleta de cores por categoria:
   - CORES_CATEGORIA: dicionário central usado tanto na pedaleira quanto no editor e catálogo.

2. Descoberta automática de efeitos:
   - descobrir_catalogo_efeitos(): varre processamento/efeitos/, importa cada módulo com
     segurança, encontra todas as subclasses de EfeitoBase e também lista os IRs (.wav)
     para o SimuladorGabinete.

3. Motor da cadeia de sinal (thread-safe para o callback de áudio):
   - class CadeiaSinal: guarda os pedais, processa o sinal em série, adiciona, remove,
     substitui, reordena e reseta pedais sem travar a thread de áudio.

4. Interfaces de terminal (zero rolagem):
   - desenhar_editor_cadeia(): visor compacto da cadeia (sem knobs) com destaque maior no
     pedal selecionado e slot [+ ADICIONAR] no final.
   - desenhar_catalogo_efeitos(): lista colorida por categoria com navegação [W/S] e filtro [A/D].
'''

import os
import sys
import shutil
import inspect
import importlib
import numpy as np

# garante acesso à raiz do projeto mesmo rodando este arquivo diretamente
PASTA_RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if PASTA_RAIZ not in sys.path:
    sys.path.append(PASTA_RAIZ)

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


def _buscar_arquivos_ir():
    """Retorna a lista de caminhos completos de arquivos .wav na pasta de IRs."""
    pasta_irs = os.path.join(PASTA_RAIZ, "recursos_arq_ext", "respostas_impulso")
    encontrados = []
    if os.path.isdir(pasta_irs):
        for raiz, _, arquivos in os.walk(pasta_irs):
            for arq in sorted(arquivos):
                if arq.lower().endswith(".wav"):
                    encontrados.append(os.path.join(raiz, arq))
    return encontrados


def descobrir_catalogo_efeitos():
    """
    Varre processamento/efeitos/ e retorna uma lista de dicionários prontos para o menu:
    [{"nome": str, "categoria": str, "modulo": str, "criar": callable}, ...]
    """
    pasta_efeitos = os.path.join(PASTA_RAIZ, "processamento", "efeitos")
    catalogo = []
    irs_disponiveis = _buscar_arquivos_ir()

    if not os.path.isdir(pasta_efeitos):
        return catalogo

    for arq in sorted(os.listdir(pasta_efeitos)):
        if not arq.endswith(".py") or arq in ("__init__.py", "efeito_base.py"):
            continue

        nome_mod = arq[:-3]
        try:
            modulo = importlib.import_module(f"processamento.efeitos.{nome_mod}")
        except Exception:
            # Ignora módulos pausados ou com dependências opcionais não instaladas
            continue

        for _, cls in inspect.getmembers(modulo, inspect.isclass):
            if cls.__module__ != modulo.__name__:
                continue
            if not issubclass(cls, EfeitoBase) or cls is EfeitoBase or inspect.isabstract(cls):
                continue

            # Verifica quantos argumentos obrigatórios o __init__ exige (além do self)
            sig = inspect.signature(cls.__init__)
            obrigatorios = [
                p for nome_p, p in sig.parameters.items()
                if nome_p != "self"
                and p.default is inspect.Parameter.empty
                and p.kind not in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD)
            ]

            # Caso 1: efeito padrão que instancia sem argumentos obrigatórios
            if len(obrigatorios) == 0:
                try:
                    teste = cls()
                    catalogo.append({
                        "nome": teste.nome,
                        "categoria": teste.categoria,
                        "modulo": nome_mod,
                        "criar": lambda c=cls: c(),
                    })
                except Exception:
                    continue

            # Caso 2: simulador de gabinete que precisa de um arquivo .wav de IR
            elif len(obrigatorios) == 1 and ("gabinete" in nome_mod.lower() or "ir" in obrigatorios[0].name.lower()):
                if not irs_disponiveis:
                    continue

                # Descobre a categoria usando o primeiro IR sem carregar todos na memória
                categoria_ir = "Neural/IR"
                try:
                    teste_ir = cls(irs_disponiveis[0])
                    categoria_ir = teste_ir.categoria
                except Exception:
                    continue

                for caminho_wav in irs_disponiveis:
                    nome_wav = os.path.splitext(os.path.basename(caminho_wav))[0]
                    catalogo.append({
                        "nome": f"Gabinete ({nome_wav})",
                        "categoria": categoria_ir,
                        "modulo": nome_mod,
                        "criar": lambda c=cls, p=caminho_wav: c(p),
                    })

    # Ordena seguindo a ordem das categorias definidas em CORES_CATEGORIA e depois por nome
    ordem_cat = {cat: i for i, cat in enumerate(CORES_CATEGORIA.keys())}
    catalogo.sort(key=lambda item: (ordem_cat.get(item["categoria"], 99), item["categoria"], item["nome"].lower()))
    return catalogo


class CadeiaSinal:
    """Gerencia a lista de pedais em série com troca atômica para o áudio em tempo real."""

    def __init__(self, efeitos=None):
        if efeitos is None:
            self._efeitos = ()
        elif isinstance(efeitos, list):
            self._efeitos = tuple(efeitos)
        elif isinstance(efeitos, tuple):
            self._efeitos = efeitos
        else:
            self._efeitos = (efeitos,)

    @property
    def efeitos(self):
        """Retorna a tupla atual de efeitos (leitura rápida e segura para o callback)."""
        return self._efeitos

    def __len__(self):
        return len(self._efeitos)

    def __getitem__(self, idx):
        return self._efeitos[idx]

    def __iter__(self):
        return iter(self._efeitos)

    def processar(self, sinal):
        """Aplica todos os pedais da cadeia em série (chamado dentro do callback de áudio)."""
        # Captura a referência da tupla uma única vez para não sofrer com edições concorrentes
        pedais = self._efeitos
        for pedal in pedais:
            sinal = pedal.executar(sinal)
        return np.clip(sinal, -1.0, 1.0)

    def adicionar(self, efeito):
        """Adiciona um pedal ao final da cadeia e retorna o índice dele."""
        nova = list(self._efeitos)
        nova.append(efeito)
        self._efeitos = tuple(nova)
        return len(self._efeitos) - 1

    def inserir(self, indice, efeito):
        """Insere um pedal em uma posição específica, empurrando os seguintes para a direita."""
        nova = list(self._efeitos)
        indice = max(0, min(indice, len(nova)))
        nova.insert(indice, efeito)
        self._efeitos = tuple(nova)
        return indice

    def substituir(self, indice, novo_efeito):
        """Troca o pedal na posição escolhida por outro."""
        if 0 <= indice < len(self._efeitos):
            nova = list(self._efeitos)
            nova[indice] = novo_efeito
            self._efeitos = tuple(nova)

    def remover(self, indice):
        """Remove o pedal escolhido e faz os demais deslizarem para a esquerda."""
        if 0 <= indice < len(self._efeitos):
            nova = list(self._efeitos)
            removido = nova.pop(indice)
            removido.resetar()
            self._efeitos = tuple(nova)

    def mover(self, indice, direcao):
        """Move o pedal uma casa para a esquerda (-1) ou direita (+1) e retorna o novo índice."""
        novo_idx = indice + direcao
        if 0 <= indice < len(self._efeitos) and 0 <= novo_idx < len(self._efeitos):
            nova = list(self._efeitos)
            nova[indice], nova[novo_idx] = nova[novo_idx], nova[indice]
            self._efeitos = tuple(nova)
            return novo_idx
        return indice

    def resetar_todos(self):
        """Limpa os buffers internos de todos os pedais da cadeia."""
        for pedal in self._efeitos:
            pedal.resetar()


def _montar_caixa_editor(efeito, numero, selecionado):
    """
    Monta uma caixinha compacta (sem knobs) com altura fixa de 7 linhas e largura de 22 colunas.
    O pedal selecionado fica visualmente maior (borda dupla 22x7 vs borda simples 20x5).
    """
    cor = CORES_CATEGORIA.get(efeito.categoria, BRANCO)
    cor_borda = cor if efeito.ativo else CINZA
    rotulo = f"[{numero}]"

    if efeito.ativo:
        led = f"{VERMELHO}●{RESET} {VERDE}ON{RESET}"
        larg_led = 4
    else:
        led = f"{CINZA}○ OFF{RESET}"
        larg_led = 5

    if selecionado:
        # Borda dupla maior (22 colunas x 7 linhas)
        cor_sel = BRANCO if not efeito.ativo else cor
        topo = f"╔═{rotulo}{'═' * max(0, 19 - len(rotulo))}╗"
        nome_fmt = efeito.nome[:18].center(20)
        cat_fmt = f"({efeito.categoria[:16]})".center(20)
        esp_e = (20 - larg_led) // 2
        esp_d = 20 - larg_led - esp_e
        rodape_sel = "▲ SELECIONADO ▲".center(20)

        return [
            f"{cor_sel}{topo}{RESET}",
            f"{cor_sel}║{' ' * 20}║{RESET}",
            f"{cor_sel}║{RESET}{cor}{nome_fmt}{RESET}{cor_sel}║{RESET}",
            f"{cor_sel}║{RESET}{CINZA}{cat_fmt}{RESET}{cor_sel}║{RESET}",
            f"{cor_sel}║{RESET}{' ' * esp_e}{led}{' ' * esp_d}{cor_sel}║{RESET}",
            f"{cor_sel}║{RESET}{AMARELO}{rodape_sel}{RESET}{cor_sel}║{RESET}",
            f"{cor_sel}╚{'═' * 20}╝{RESET}",
        ]
    else:
        # Borda simples menor (20 colunas x 5 linhas) centralizada dentro da célula 22x7
        topo = f"┌─{rotulo}{'─' * max(0, 17 - len(rotulo))}┐"
        nome_fmt = efeito.nome[:16].center(18)
        cat_fmt = f"({efeito.categoria[:14]})".center(18)
        esp_e = (18 - larg_led) // 2
        esp_d = 18 - larg_led - esp_e

        return [
            " " * 22,
            f" {cor_borda}{topo}{RESET} ",
            f" {cor_borda}│{RESET}{cor}{nome_fmt}{RESET}{cor_borda}│{RESET} ",
            f" {cor_borda}│{RESET}{CINZA}{cat_fmt}{RESET}{cor_borda}│{RESET} ",
            f" {cor_borda}│{RESET}{' ' * esp_e}{led}{' ' * esp_d}{cor_borda}│{RESET} ",
            f" {cor_borda}└{'─' * 18}┘{RESET} ",
            " " * 22,
        ]


def _montar_caixa_adicionar(selecionado):
    """Monta o slot final [+ ADICIONAR] no mesmo tamanho de célula (22x7)."""
    if selecionado:
        return [
            f"{VERDE}╔═[+]════════════════╗{RESET}",
            f"{VERDE}║{' ' * 20}║{RESET}",
            f"{VERDE}║{RESET}{VERDE}{'+ ADICIONAR'.center(20)}{RESET}{VERDE}║{RESET}",
            f"{VERDE}║{RESET}{CINZA}{'novo pedal'.center(20)}{RESET}{VERDE}║{RESET}",
            f"{VERDE}║{' ' * 20}║{RESET}",
            f"{VERDE}║{RESET}{AMARELO}{'▲ [Enter] ABRIR ▲'.center(20)}{RESET}{VERDE}║{RESET}",
            f"{VERDE}╚{'═' * 20}╝{RESET}",
        ]
    else:
        return [
            " " * 22,
            f" {CINZA}┌─[+]──────────────┐{RESET} ",
            f" {CINZA}│{'+ ADICIONAR'.center(18)}│{RESET} ",
            f" {CINZA}│{'novo pedal'.center(18)}│{RESET} ",
            f" {CINZA}│{' ' * 18}│{RESET} ",
            f" {CINZA}└{'─' * 18}┘{RESET} ",
            " " * 22,
        ]


def desenhar_editor_cadeia(cadeia, idx_selecionado, mensagem=""):
    """Desenha a tela de edição da cadeia de sinal (adicionar, trocar, remover e reordenar)."""
    term = shutil.get_terminal_size((100, 30))
    largura_term = term.columns
    altura_term = term.lines
    largura_barra = min(max(64, largura_term - 2), 96)

    efeitos = cadeia.efeitos
    caixas = [
        _montar_caixa_editor(pedal, i + 1, i == idx_selecionado)
        for i, pedal in enumerate(efeitos)
    ]
    caixas.append(_montar_caixa_adicionar(idx_selecionado == len(efeitos)))

    # Cada célula tem 22 colunas + 3 colunas de conector ("──►") = 25 colunas
    altura_caixa = 7
    por_linha = max(1, (largura_term - 4) // 25)
    fileiras = [caixas[i:i + por_linha] for i in range(0, len(caixas), por_linha)]
    fileira_sel = idx_selecionado // por_linha

    espaco_cadeia = max(altura_caixa + 1, altura_term - 10)
    fileiras_por_pag = max(1, espaco_cadeia // (altura_caixa + 1))
    total_pags = (len(fileiras) + fileiras_por_pag - 1) // fileiras_por_pag
    pag_atual = fileira_sel // fileiras_por_pag
    ini = pag_atual * fileiras_por_pag
    fileiras_visiveis = fileiras[ini:ini + fileiras_por_pag]

    info_pag = f"  |  Pág {pag_atual + 1}/{total_pags}" if total_pags > 1 else ""
    qtd_txt = f"{len(efeitos)} pedal" if len(efeitos) == 1 else f"{len(efeitos)} pedais"

    saida = [
        "=" * largura_barra,
        f" {AMARELO}EDITOR DA CADEIA DE SINAL{RESET}  |  {qtd_txt} na cadeia{info_pag}",
        "=" * largura_barra,
        "",
    ]

    for grupo in fileiras_visiveis:
        for linha_idx in range(altura_caixa):
            sep = f"{CINZA}──►{RESET}" if linha_idx == 3 else "   "
            saida.append(" " + sep.join(c[linha_idx] for c in grupo))
        saida.append("")

    if mensagem:
        saida.append(f" {AMARELO}» {mensagem}{RESET}")
    else:
        if idx_selecionado < len(efeitos):
            p_sel = efeitos[idx_selecionado]
            cor_sel = CORES_CATEGORIA.get(p_sel.categoria, BRANCO)
            saida.append(
                f" Selecionado: {cor_sel}[{idx_selecionado + 1}] {p_sel.nome}{RESET} "
                f"{CINZA}({p_sel.categoria}){RESET}  —  [Enter] Trocar  |  [X] Remover"
            )
        else:
            saida.append(f" Selecionado: {VERDE}[+] Adicionar novo pedal no final da cadeia{RESET}")

    saida.append("-" * largura_barra)
    saida.append(f" {CIANO}[A/D]{RESET} Selecionar  |  {CIANO}[Enter/Espaço]{RESET} Trocar/Adicionar  |  {CIANO}[N]{RESET} Inserir Novo")
    saida.append(f" {CIANO}[X]{RESET} Remover       |  {CIANO}[J/L]{RESET} Mover Ordem  |  {CIANO}[E/ESC]{RESET} Voltar à Pedaleira  |  [Q] Sair")
    saida.append("-" * largura_barra)

    saida = saida[:max(1, altura_term - 1)]
    conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
    sys.stdout.write(conteudo)
    sys.stdout.flush()


def desenhar_catalogo_efeitos(catalogo, categorias, idx_cat, idx_item, titulo_acao):
    """Desenha o seletor de efeitos com cores por categoria, filtro [A/D] e lista [W/S]."""
    term = shutil.get_terminal_size((100, 30))
    largura_term = term.columns
    altura_term = term.lines
    largura_barra = min(max(64, largura_term - 2), 96)

    cat_atual = categorias[idx_cat]
    itens = catalogo if cat_atual == "Todos" else [it for it in catalogo if it["categoria"] == cat_atual]

    # Monta a barra de abas de categoria (quebrando linha automaticamente se precisar)
    linhas_abas = []
    linha_atual = " Categorias: "
    larg_atual = 13

    for i, cat in enumerate(categorias):
        cor = CIANO if cat == "Todos" else CORES_CATEGORIA.get(cat, BRANCO)
        if i == idx_cat:
            bloco = f"{cor}[► {cat}]{RESET}"
            tam_vis = len(cat) + 4
        else:
            bloco = f"{CINZA}{cat}{RESET}"
            tam_vis = len(cat)

        if larg_atual + tam_vis + 2 > largura_barra and larg_atual > 13:
            linhas_abas.append(linha_atual)
            linha_atual = "             " + bloco + "  "
            larg_atual = 13 + tam_vis + 2
        else:
            linha_atual += bloco + "  "
            larg_atual += tam_vis + 2

    linhas_abas.append(linha_atual)

    saida = [
        "=" * largura_barra,
        f" {CIANO}CATÁLOGO DE EFEITOS{RESET}  |  {titulo_acao}",
        "=" * largura_barra,
    ]
    saida.extend(linhas_abas)
    saida.append("-" * largura_barra)

    if not itens:
        saida.append("")
        saida.append(f" {CINZA}Nenhum efeito encontrado nesta categoria.{RESET}")
        saida.append("")
    else:
        idx_item = max(0, min(idx_item, len(itens) - 1))
        # Reserva linhas para cabeçalho, abas e rodapé para nunca rolar o terminal
        linhas_fixas = len(saida) + 5
        max_visiveis = max(4, altura_term - linhas_fixas)

        inicio = max(0, idx_item - max_visiveis // 2)
        fim = min(len(itens), inicio + max_visiveis)
        inicio = max(0, fim - max_visiveis)

        for i in range(inicio, fim):
            it = itens[i]
            cor = CORES_CATEGORIA.get(it["categoria"], BRANCO)
            etiqueta_cat = f"[{it['categoria']}]"
            origem = f"({it['modulo']}.py)"

            if i == idx_item:
                linha = (
                    f" {AMARELO}►{RESET} "
                    f"{cor}{etiqueta_cat:<13}{RESET} "
                    f"{BRANCO}{it['nome']:<32}{RESET} "
                    f"{CINZA}{origem}{RESET}"
                )
            else:
                linha = (
                    f"   "
                    f"{cor}{etiqueta_cat:<13}{RESET} "
                    f"{it['nome']:<32} "
                    f"{CINZA}{origem}{RESET}"
                )
            saida.append(linha)

        # Indicador discreto se houver mais itens acima ou abaixo
        if len(itens) > max_visiveis:
            saida.append(f" {CINZA}({idx_item + 1}/{len(itens)} efeitos — use [W/S] para rolar){RESET}")

    saida.append("-" * largura_barra)
    saida.append(f" {CIANO}[W/S]{RESET} Escolher Efeito  |  {CIANO}[A/D]{RESET} Filtrar Categoria  |  {CIANO}[Enter/Espaço]{RESET} Confirmar")
    saida.append(f" {CIANO}[ESC] ou [E]{RESET} Voltar ao Editor  |  [Q] Sair")
    saida.append("-" * largura_barra)

    saida = saida[:max(1, altura_term - 1)]
    conteudo = "\033[H" + "\n".join(linha + "\033[K" for linha in saida) + "\033[J"
    sys.stdout.write(conteudo)
    sys.stdout.flush()


if __name__ == "__main__":
    catalogo = descobrir_catalogo_efeitos()
    print(f"Efeitos descobertos em processamento/efeitos/ ({len(catalogo)}):\n")
    for it in catalogo:
        cor = CORES_CATEGORIA.get(it["categoria"], BRANCO)
        print(f"  {cor}[{it['categoria']:<10}]{RESET} {it['nome']:<30} ({it['modulo']}.py)")