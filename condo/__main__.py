"""Contas do condomínio: adiantamentos, cobranças, pagamentos e reembolsos.

Todos os movimentos ficam em movimentos.csv. Os saldos são sempre
recalculados a partir da lista de movimentos (nada é apagado).
"""
import sys
from .cli import build_parser
from .manager import Manager
from .errors import ManagerError
from .db import Database


def main(argv: list[str] | None = None) -> int:

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd is None:
        parser.print_help()
        return 0

    db = Database(args.db)
    try:
        man = Manager(args.ficheiro, db)
        if args.cmd == "status":
            man.print_status()
        elif args.cmd == "tabela":
            man.print_table()
        elif args.cmd == "adiantamento":
            print(man.criar_adiantamento(args.pessoa, args.fracao,
                                         args.valor, args.descricao,
                                         data=args.data))
        elif args.cmd == "cobranca":
            print(man.criar_cobranca(args.refs, args.valor,
                                     data=args.data))
        elif args.cmd == "pagamento":
            man.registar_pagamento(args.fracao, args.cobranca, args.valor,
                                   args.recebido_por, data=args.data)
        elif args.cmd == "reembolso":
            man.reembolsar(args.pessoa, args.valor, data=args.data)
    except ManagerError as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
