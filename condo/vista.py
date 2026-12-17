def mostrar_movimentos(movimentos: list) -> None:
    if not movimentos:
        print("  (sem movimentos)")
    for m in movimentos:
        print(f"  {m}")


def mostrar_status(status: dict) -> None:
    print(f"Caixa: {status['caixa']:.2f} €")
    for fracao, valor in status["devedores"].items():
        print(f"Fração {fracao} deve: {valor:.2f} €")
    for pessoa, valor in status["credores"].items():
        if valor > 0:
            print(f"O condomínio deve a {pessoa}: {valor:.2f} €")
        elif valor < 0:
            print(f"{pessoa} tem {-valor:.2f} € do condomínio "
                  "(entregar à caixa)")

    if status["por_liquidar"]:
        print("\nAdiantamentos por liquidar:")
        for m in status["por_liquidar"]:
            print(f"   {m.ref:<8} {m.pessoa:<10} {m.valor:>8.2f} €  "
                  f"{m.descricao}")

    if status["em_aberto"]:
        print("\nCobranças em aberto:")
        for ref, fracoes in status["em_aberto"].items():
            partes = "  ".join(f"{f} {v:.2f} €" for f, v in fracoes.items())
            print(f"   {ref:<12} {partes}")


def mostrar_resumo(novos: list, status: dict) -> None:
    print("Registado:")
    mostrar_movimentos(novos)
    print()
    mostrar_status(status)
