"""Contas do condomínio: adiantamentos, cobranças, pagamentos e reembolsos.

Todos os movimentos ficam em movimentos.csv. Os saldos são sempre
recalculados a partir da lista de movimentos (nada é apagado).
"""
import sys
import os
from dotenv import load_dotenv
from .cli import build_parser
from .manager import Manager
from .errors import ManagerError
from .db import Database
from .vista import mostrar_movimentos, mostrar_status, mostrar_resumo
from .correio import enviar, texto_convite

load_dotenv()
URL_SITE = os.environ.get("CONDO_URL", "http://127.0.0.1:5000")


def main(argv: list[str] | None = None) -> int:

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.cmd is None:
        parser.print_help()
        return 0

    db = None
    try:
        db = Database(args.db)

        if args.cmd == "convidar":
            row = db.exigir_pessoa(args.pessoa)
            token = db.criar_convite(row["id"], args.dias)
            link = f"{URL_SITE}/convite/{token}"
            print(f"Convite para {row['nome_comp']} "
                  f"(válido {args.dias} dias):")
            print(link)

            if args.enviar:
                if not row["email"]:
                    print(f"Erro: {args.pessoa} não tem email!",
                          file=sys.stderr)
                    return 0
                try:
                    assunto, corpo = texto_convite(row["nome_curto"],
                                                   link, args.dias)
                    enviar(row["email"], assunto, corpo)

                except ManagerError as e:
                    print(f"Warning: {e}", file=sys.stderr)
                    print("O convite foi criado: envie o link acima à mão.",
                          file=sys.stderr)

                else:
                    print(f"Email enviado para {row['email']}")

            return 0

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
