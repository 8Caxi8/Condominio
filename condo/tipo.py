from enum import Enum


class Tipo(str, Enum):
    DESPESA = "despesa"            # paga pela caixa do condomínio
    ADIANTAMENTO = "adiantamento"  # paga do bolso por uma pessoa
    COBRANCA = "cobranca"          # quota-parte pedida a uma fração
    COMPENSACAO = "compensacao"    # quota-parte da fração de quem adiantou
    PAGAMENTO = "pagamento"        # fração paga (à caixa ou a uma pessoa)
    REEMBOLSO = "reembolso"        # caixa devolve dinheiro a uma pessoa

    @property
    def rotulo(self) -> str:
        return {Tipo.DESPESA: "Despesa",
                Tipo.ADIANTAMENTO: "Adiantamento",
                Tipo.COBRANCA: "Cobrança",
                Tipo.COMPENSACAO: "Compensação",
                Tipo.PAGAMENTO: "Pagamento",
                Tipo.REEMBOLSO: "Reembolso"}[self]
