"""Contas do condomínio: adiantamentos, cobranças, pagamentos e reembolsos.

Todos os movimentos ficam em movimentos.csv. Os saldos são sempre
recalculados a partir da lista de movimentos (nada é apagado).
"""
import argparse
import csv
import sys
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_UP
from enum import Enum
from pathlib import Path

CAMPOS = ["data", "tipo", "ref", "cobre", "fracao", "pessoa", "valor",
          "descricao"]
CENT = Decimal("0.01")
ZERO = Decimal("0")


class ManagerError(Exception):
    pass


class Tipo(str, Enum):
    DESPESA = "despesa"            # paga pela caixa do condomínio
    ADIANTAMENTO = "adiantamento"  # paga do bolso por uma pessoa
    COBRANCA = "cobranca"          # quota-parte pedida a uma fração
    COMPENSACAO = "compensacao"    # quota-parte da fração de quem adiantou
    PAGAMENTO = "pagamento"        # fração paga (à caixa ou a uma pessoa)
    REEMBOLSO = "reembolso"        # caixa devolve dinheiro a uma pessoa


@dataclass
class Movimento:
    data: str
    tipo: Tipo
    ref: str
    fracao: str
    pessoa: str
    valor: Decimal
    descricao: str
    cobre: list[str] = field(default_factory=list)

    @classmethod
    def from_row(cls, row: dict, linha: int) -> "Movimento":
        try:
            return cls(
                data=row["data"],
                tipo=Tipo(row["tipo"]),
                ref=row.get("ref", "") or "",
                fracao=row.get("fracao", "") or "",
                pessoa=row.get("pessoa", "") or "",
                valor=Decimal(row["valor"]),
                descricao=row.get("descricao", "") or "",
                cobre=[r for r in (row.get("cobre") or "").split(";") if r],
            )
        except (KeyError, ValueError, InvalidOperation) as e:
            raise ManagerError(f"linha {linha} inválida: {e}") from e

    def to_row(self) -> dict:
        return {
            "data": self.data,
            "tipo": self.tipo.value,
            "ref": self.ref,
            "cobre": ";".join(self.cobre),
            "fracao": self.fracao,
            "pessoa": self.pessoa,
            "valor": str(self.valor),
            "descricao": self.descricao,
        }


class Manager:
    FRACOES = ["A", "B", "C", "D"]

    def __init__(self, path: Path):
        if not path.exists():
            raise ManagerError(f"{path} não existe!")
        self.mov_path = path
        self.import_data()
        self.setup_saldos()

    # ---------- leitura e escrita ----------

    def import_data(self):
        self.movements: list[Movimento] = []
        try:
            with open(self.mov_path, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != CAMPOS:
                    raise ManagerError(
                        f"cabeçalho esperado: {','.join(CAMPOS)}")
                for n, row in enumerate(reader, start=2):
                    self.movements.append(Movimento.from_row(row, n))
        except OSError as e:
            raise ManagerError(f"erro a ler {self.mov_path}: {e}") from e

    def _gravar(self, novos: list[Movimento]):
        with open(self.mov_path, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CAMPOS)
            writer.writerows(m.to_row() for m in novos)
        self.movements.extend(novos)
        self.setup_saldos()

    # ---------- saldos ----------

    def setup_saldos(self):
        """caixa: dinheiro do condomínio.
        cada_fracao: < 0 = a fração deve ao condomínio.
        cada_credor: > 0 = o condomínio deve à pessoa;
                     < 0 = a pessoa tem dinheiro do condomínio
                     (ex.: cêntimos do arredondamento)."""
        self.caixa = ZERO
        self.cada_fracao = {f: ZERO for f in self.FRACOES}
        self.cada_credor: dict[str, Decimal] = {}
        self.adiantamentos: dict[str, Movimento] = {}

        for m in self.movements:
            if m.tipo == Tipo.DESPESA:
                self.caixa -= m.valor
            elif m.tipo == Tipo.ADIANTAMENTO:
                self.adiantamentos[m.ref] = m
                self._credor(m.pessoa, m.valor)
            elif m.tipo == Tipo.COBRANCA:
                self.cada_fracao[m.fracao] -= m.valor
            elif m.tipo == Tipo.COMPENSACAO:
                # a fração de quem adiantou "paga" descontando no crédito
                self._credor(m.pessoa, -m.valor)
            elif m.tipo == Tipo.PAGAMENTO:
                self.cada_fracao[m.fracao] += m.valor
                if m.pessoa:   # dinheiro recebido por uma pessoa
                    self._credor(m.pessoa, -m.valor)
                else:          # dinheiro entrou na caixa
                    self.caixa += m.valor
            elif m.tipo == Tipo.REEMBOLSO:
                self.caixa -= m.valor
                self._credor(m.pessoa, -m.valor)

    def _credor(self, pessoa: str, valor: Decimal):
        self.cada_credor[pessoa] = self.cada_credor.get(pessoa, ZERO) + valor

    def ja_cobrado(self, ref: str) -> bool:
        return any(m.tipo in (Tipo.COBRANCA, Tipo.COMPENSACAO)
                   and ref in m.cobre for m in self.movements)

    def em_aberto_cobranca(self, cob_ref: str) -> Decimal:
        """Quanto falta as frações pagarem de uma cobrança."""
        cobrado = sum((m.valor for m in self.movements
                       if m.tipo == Tipo.COBRANCA and m.ref == cob_ref), ZERO)
        pago = sum((m.valor for m in self.movements
                    if m.tipo == Tipo.PAGAMENTO and m.ref == cob_ref), ZERO)
        return cobrado - pago

    def devedores(self) -> dict[str, Decimal]:
        return {f: -s for f, s in self.cada_fracao.items() if s < 0}

    def _proxima_ref(self, prefixo: str) -> str:
        n = sum(1 for r in {m.ref for m in self.movements}
                if r.startswith(prefixo + "-"))
        return f"{prefixo}-{n + 1:03d}"

    # ---------- operações ----------

    def criar_adiantamento(self, pessoa: str, fracao: str, valor: Decimal,
                           descricao: str, data: str | None = None) -> str:
        self._validar_fracao(fracao)
        self._validar_valor(valor)
        ref = self._proxima_ref("ADI")
        self._gravar([Movimento(data or date.today().isoformat(),
                                Tipo.ADIANTAMENTO, ref, fracao, pessoa,
                                valor, descricao)])
        return ref

    def criar_cobranca(self, refs: list[str], valor: Decimal | None = None,
                       data: str | None = None) -> str:
        if not refs:
            raise ManagerError("indique pelo menos uma referência")
        adiants = []
        for r in refs:
            if r not in self.adiantamentos:
                raise ManagerError(f"ref {r} não existe!")
            if self.ja_cobrado(r):
                raise ManagerError(f"ref {r} já tem cobrança!")
            adiants.append(self.adiantamentos[r])

        pessoas = {a.pessoa for a in adiants}
        fracoes = {a.fracao for a in adiants}
        if len(pessoas) != 1 or len(fracoes) != 1:
            raise ManagerError("as referências têm de ser da mesma pessoa "
                               "e da mesma fração")
        pessoa, frac_credor = pessoas.pop(), fracoes.pop()

        total = sum((a.valor for a in adiants), ZERO)
        if valor is None:
            valor = total
        if not (ZERO < valor <= total):
            raise ManagerError(f"valor {valor} incorrecto (máx. {total})")

        parte = self.dividir(valor, len(self.FRACOES))
        data = data or date.today().isoformat()
        cob_ref = self._proxima_ref("COB")
        descricao = "Rateio " + ", ".join(a.descricao for a in adiants)

        novos = []
        for f in self.FRACOES:
            credor = (f == frac_credor)
            novos.append(Movimento(
                data, Tipo.COMPENSACAO if credor else Tipo.COBRANCA,
                cob_ref, f, pessoa if credor else "", parte, descricao,
                cobre=list(refs)))
        self._gravar(novos)
        return cob_ref

    def registar_pagamento(self, fracao: str, cob_ref: str, valor: Decimal,
                           recebido_por: str = "", data: str | None = None):
        self._validar_fracao(fracao)
        self._validar_valor(valor)
        if not any(m.ref == cob_ref and m.tipo == Tipo.COBRANCA
                   and m.fracao == fracao for m in self.movements):
            raise ManagerError(f"a fração {fracao} não tem a cobrança "
                               f"{cob_ref}")
        self._gravar([Movimento(data or date.today().isoformat(),
                                Tipo.PAGAMENTO, cob_ref, fracao,
                                recebido_por, valor, "Pagamento")])

    def reembolsar(self, pessoa: str, valor: Decimal,
                   data: str | None = None):
        self._validar_valor(valor)
        if valor > self.caixa:
            raise ManagerError(f"caixa insuficiente ({self.caixa})")
        if valor > self.cada_credor.get(pessoa, ZERO):
            raise ManagerError(f"o condomínio só deve "
                               f"{self.cada_credor.get(pessoa, ZERO)} "
                               f"a {pessoa}")
        self._gravar([Movimento(data or date.today().isoformat(),
                                Tipo.REEMBOLSO, self._proxima_ref("REE"),
                                "", pessoa, valor, "Reembolso")])

    # ---------- auxiliares ----------

    @staticmethod
    def dividir(total: Decimal, n: int) -> Decimal:
        """Parte igual para cada fração, arredondada ao cêntimo para cima."""
        return (total / n).quantize(CENT, rounding=ROUND_UP)

    def _validar_fracao(self, fracao: str):
        if fracao not in self.FRACOES:
            raise ManagerError(f"fração {fracao} não existe")

    @staticmethod
    def _validar_valor(valor: Decimal):
        if valor <= ZERO:
            raise ManagerError("o valor tem de ser positivo")

    def print_table(self):
        for m in self.movements:
            print(f"{m.data}  {m.tipo.value:<12} {m.ref:<8} {m.fracao:<1} "
                  f"{m.pessoa:<8} {m.valor:>8}  {m.descricao}")

    def print_status(self):
        print(f"Caixa: {self.caixa} €")
        for f, v in self.devedores().items():
            print(f"Fração {f} deve: {v} €")
        for p, v in self.cada_credor.items():
            if v > 0:
                print(f"O condomínio deve a {p}: {v} €")
            elif v < 0:
                print(f"{p} tem {-v} € do condomínio (entregar à caixa)")


def _decimal(texto: str) -> Decimal:
    try:
        return Decimal(texto.replace(",", "."))
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"valor inválido: {texto}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Contas do condomínio")
    p.add_argument("--ficheiro", type=Path, default=Path("movimentos.csv"))
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("status", help="saldos, devedores e credores")
    sub.add_parser("tabela", help="lista todos os movimentos")

    a = sub.add_parser("adiantamento", help="alguém pagou do bolso")
    a.add_argument("pessoa")
    a.add_argument("fracao")
    a.add_argument("valor", type=_decimal)
    a.add_argument("descricao")

    c = sub.add_parser("cobranca", help="dividir adiantamentos pelas frações")
    c.add_argument("refs", nargs="+", help="ex.: ADI-001 ADI-002")
    c.add_argument("--valor", type=_decimal,
                   help="só parte do total (o resto paga a caixa)")

    pg = sub.add_parser("pagamento", help="uma fração pagou")
    pg.add_argument("fracao")
    pg.add_argument("cobranca")
    pg.add_argument("valor", type=_decimal)
    pg.add_argument("--recebido-por", default="",
                    help="se o dinheiro foi para uma "
                    "pessoa e não para a conta")

    r = sub.add_parser("reembolso", help="a caixa devolve a quem adiantou")
    r.add_argument("pessoa")
    r.add_argument("valor", type=_decimal)

    args = p.parse_args(argv)
    try:
        man = Manager(args.ficheiro)
        if args.cmd == "status":
            man.print_status()
        elif args.cmd == "tabela":
            man.print_table()
        elif args.cmd == "adiantamento":
            print(man.criar_adiantamento(args.pessoa, args.fracao,
                                         args.valor, args.descricao))
        elif args.cmd == "cobranca":
            print(man.criar_cobranca(args.refs, args.valor))
        elif args.cmd == "pagamento":
            man.registar_pagamento(args.fracao, args.cobranca, args.valor,
                                   args.recebido_por)
        elif args.cmd == "reembolso":
            man.reembolsar(args.pessoa, args.valor)
    except ManagerError as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
