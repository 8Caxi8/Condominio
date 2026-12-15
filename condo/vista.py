def mostrar_movimentos(movimentos: list) -> None:
    for m in movimentos:
        print(f"  {m}")


def mostrar_status(status: dict) -> None:
    print(f"Caixa: {status['caixa']:.2f} €")
    for fracao, valor in status["devedores"].items():
        print(f"Fração {fracao} deve: {valor} €")
    for pessoa, valor in status["credores"].items():
        if valor > 0:
            print(f"O condomínio deve a {pessoa}: {valor} €")
        elif valor < 0:
            print(f"{pessoa} tem {-valor} € do condomínio "
                  "(entregar à caixa)")


def mostrar_resumo(novos: list, status: dict) -> None:
    print("Registado:")
    mostrar_movimentos(novos)
    print()
    mostrar_status(status)
