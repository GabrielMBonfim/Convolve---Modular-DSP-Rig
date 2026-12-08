'''
    efeito_base.py usa Orientação a Objetos (Herança). 
    A ideia é escrever uma única vez tudo o que é comum a todos os pedais, 
    para que no futuro você só precise programar a matemática de cada efeito.
'''

from abc import ABC, abstractmethod


# classe é um molde abstrato
class EfeitoBase(ABC): 
    def __init__(self, nome, categoria, taxa_amostragem=44100):
        self.nome = nome
        self.categoria = categoria
        self.taxa_amostragem = taxa_amostragem
        self.ativo = True
        self.parametros = {}
        
    def definir_parametro(self, chave, novo_valor):
        
        if chave not in self.parametros:
            raise KeyError('Chave não encontrada')
        
        parametro = self.parametros[chave]
        valor_travado = max(parametro["min"], min(parametro["max"], novo_valor)) # não deixa passar do máximo e não deixa cair abaixo do mínimo
        parametro["valor"] = valor_travado    

    @abstractmethod     # Obriga qualquer pedal futuro (Overdrive, Delay, etc) a criar a própria função processar
    def processar(self, bloco):
        pass

    def executar(self, bloco):
        if not self.ativo :
            return bloco
        else:
            return self.processar(bloco)
        
    def resetar(self):  # para pedais com memória reescreverem depois
        pass