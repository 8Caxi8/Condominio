"""Contas do condomínio: adiantamentos, cobranças, pagamentos e reembolsos.

Todos os movimentos ficam em movimentos.csv. Os saldos são sempre
recalculados a partir da lista de movimentos (nada é apagado).
"""
import argparse
import sys
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_UP
from pathlib import Path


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
