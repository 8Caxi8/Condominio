"""Contas do condomínio: adiantamentos, cobranças, pagamentos e reembolsos.

Todos os movimentos ficam em movimentos.csv. Os saldos são sempre
recalculados a partir da lista de movimentos (nada é apagado).
"""
import sys
from .cli import build_parser
from .manager import Manager
from .errors import ManagerError
from .db import Database
from .vista import mostrar_movimentos, mostrar_status, mostrar_resumo


def main(argv: list[str] | None = None) -> int:

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd is None:
        parser.print_help()
        return 0

    db = None
    try:
        db = Database(args.db)
        man = Manager(args.ficheiro, db)
        if args.cmd == "status":
            mostrar_status(man.status())
        elif args.cmd == "tabela":
            mostrar_movimentos(man.movements)
        elif args.cmd == "adiantamento":
            novos = man.criar_adiantamento(args.pessoa, args.fracao,
                                           args.valor, args.descricao,
                                           data=args.data)
            mostrar_resumo(novos, man.status())
        elif args.cmd == "cobranca":
            novos = man.criar_cobranca(args.refs, args.valor,
                                       data=args.data)
            mostrar_resumo(novos, man.status())
        elif args.cmd == "pagamento":
            novos = man.registar_pagamento(args.fracao, args.cobranca,
                                           args.valor,
                                           args.recebido_por, data=args.data)
            mostrar_resumo(novos, man.status())
        elif args.cmd == "reembolso":
            novos = man.reembolsar(args.refs, args.pessoa,
                                   args.valor, args.data)
            mostrar_resumo(novos, man.status())
        elif args.cmd == "quota":
            novos = man.criar_quota(args.mes, args.valor, data=args.data)
            mostrar_resumo(novos, man.status())
    except ManagerError as e:
        print(f"Erro: {e}", file=sys.stderr)
        return 1
    finally:
        if db:
            db.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
