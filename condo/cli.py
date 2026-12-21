import argparse
from decimal import Decimal, InvalidOperation
from pathlib import Path

FICHEIRO_PADRAO = Path("db/movimentos.csv")


def _decimal(texto: str) -> Decimal:
    """Converte '12,49 ou '12.49 em Decimal;
    argparse mostra o erro se falhar"""
    try:
        return Decimal(texto.replace(",", "."))
    except InvalidOperation:
        raise argparse.ArgumentTypeError(f"valor inválido: {texto}")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="condo",
                                description="Contas do condomínio")
    p.add_argument("--ficheiro", type=Path, default=FICHEIRO_PADRAO,
                   metavar="CAMINHO",
                   help=f"ficheiro de movimentos (padrão: {FICHEIRO_PADRAO})")
    sub = p.add_subparsers(dest="cmd", title="comandos")

    p.add_argument("--db", type=Path, default=Path("db/fracoes.db"),
                   metavar="CAMINHO",
                   help="base de dados (padrão: db/fracoes.db)")

    p.add_argument("--data",
                   help="data do movimento AAAA-MM-DD (padrão: hoje)")
    sub.add_parser("status", help="saldos, devedores e credores")
    sub.add_parser("tabela", help="lista todos os movimentos")

    a = sub.add_parser("adiantamento", help="alguém pagou do bolso")
    a.add_argument("pessoa")
    a.add_argument("fracao", choices=["A", "B", "C", "D"])
    a.add_argument("valor", type=_decimal)
    a.add_argument("descricao")

    c = sub.add_parser("cobranca", help="dividir adiantamentos pelas frações")
    c.add_argument("refs", nargs="+", help="ex.: ADI-001 ADI-002")
    c.add_argument("--valor", type=_decimal,
                   help="só parte do total (o resto paga a caixa)")

    pg = sub.add_parser("pagamento", help="uma fração pagou")
    pg.add_argument("fracao", choices=["A", "B", "C", "D"])
    pg.add_argument("cobranca", help="ex.: COB-001, QUO-2026-01")
    pg.add_argument("valor", type=_decimal)
    pg.add_argument("--recebido-por", default="",
                    help="se o dinheiro foi para uma "
                    "pessoa e não para a conta")

    r = sub.add_parser("reembolso", help="a caixa devolve a quem adiantou")
    r.add_argument("pessoa")
    r.add_argument("refs", nargs="+", help="ex.: ADI-001 ADI-002")
    r.add_argument("valor", type=_decimal)

    q = sub.add_parser("quota", help="criação da quota mensal")
    q.add_argument("mes", help="AAAA-MM")
    q.add_argument("--valor", type=_decimal, default=Decimal("20"))

    cv = sub.add_parser("convidar", help="gera um link de "
                        "convite para criar conta")
    cv.add_argument("pessoa", help="username")
    cv.add_argument("--dias", type=int, default=7)
    cv.add_argument("--enviar", action="store_true",
                    help="envia o convite por email à pessoa")

    return p
