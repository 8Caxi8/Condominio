from flask import (Flask, render_template,
                   request, session, redirect, url_for, abort)
from pathlib import Path
from decimal import Decimal
from condo.db import Database
from condo.manager import Manager, ManagerError
import os
from functools import wraps
import sys
from datetime import date

MESES = ["jan", "fev", "mar", "abr", "mai", "jun",
         "jul", "ago", "set", "out", "nov", "dez"]
RAIZ = Path(__file__).resolve().parent.parent   # .../Condominio
app = Flask(__name__)
app.config["FICHEIRO"] = Path(os.environ.get("CONDO_FICHEIRO",
                                             RAIZ / "db" / "movimentos.csv"))
app.config["DB"] = Path(os.environ.get("CONDO_DB", RAIZ / "db" / "fracoes.db"))
try:
    app.config["SECRET_KEY"] = os.environ["CONDO_SECRET_KEY"]
except KeyError:
    print("Faltou criar o segredo 'CONDO_SECRET_KEY'", file=sys.stderr)
    sys.exit(1)


def iniciais(nome: str) -> str:
    partes = nome.split()
    if not partes:
        return "?"
    if len(partes) > 1:
        return (partes[0][0] + partes[-1][0]).upper()
    return partes[0][0].upper()


def login_obrigatorio(f):
    @wraps(f)
    def nova(*args, **kwargs):
        if "pessoa_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return nova


def admin_obrigatorio(f):
    @wraps(f)
    def nova(*args, **kwargs):
        if session.get("papel") != "admin":
            abort(403)
        return f(*args, **kwargs)
    return nova


@app.context_processor
def dados_comuns():
    db = Database(app.config["DB"])
    try:
        andares = db.andares()
        dados = {"andares": andares}

        if "username" in session:
            man = Manager(app.config["FICHEIRO"], db)
            dados["caixa"] = man.caixa
            dados["reserva"] = man.fundo_reserva
            dados["minhas"] = [
                {"fracao": f,
                 "andar": andares[f],
                 "divida": sum(man.em_aberto_por_fracao[f].values(),
                               Decimal("0")),
                 "movimentos": man.movimentos_da_fracao(f)[:5],
                 "detalhe": [{
                     "ref": ref,
                     "valor": valor,
                     "descricao": man.descricoes.get(ref, "")}
                     for ref, valor in man.em_aberto_por_fracao[f].items()]}
                for f in db.fracoes_de(session["username"])
            ]
            if dados["minhas"]:
                ativa = session.get("fracao_ativa")
                dados["ativa"] = next(
                    (m for m in dados["minhas"] if m["fracao"] == ativa),
                    dados["minhas"][0]
                )
        return dados
    finally:
        db.close()


@app.route("/")
def inicio():
    return render_template("inicio.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = Database(app.config["DB"])
        try:
            row = db.verificar_login(request.form["login"],
                                     request.form["password"])
            if row is None:
                return render_template("login.html",
                                       erro="Login ou "
                                       "palavra-passe incorretos",
                                       login=request.form["login"])
            session.clear()
            session["pessoa_id"] = row["id"]
            session["username"] = row["username"]
            session["nome_curto"] = row["nome_curto"]
            session["initials"] = iniciais(row["nome_comp"])
            session["papel"] = row["papel"]
            return redirect(url_for("inicio"))
        finally:
            db.close()

    return render_template("login.html")


@app.route("/estado")
@login_obrigatorio
@admin_obrigatorio
def estado():
    db = Database(app.config["DB"])
    try:
        man = Manager(app.config["FICHEIRO"], db)
        return render_template("estado.html", estado=man.status())
    finally:
        db.close()


@app.route("/movimentos")
@login_obrigatorio
@admin_obrigatorio
def movimentos():
    db = Database(app.config["DB"])
    try:
        man = Manager(app.config["FICHEIRO"], db)
        return render_template("movimentos.html", movimentos=man.movements)
    finally:
        db.close()


@app.route("/minha-fracao")
@login_obrigatorio
def minha_fracao():
    db = Database(app.config["DB"])
    try:
        man = Manager(app.config["FICHEIRO"], db)
        fracoes = db.fracoes_de(session["username"])
        detalhes = {}
        dividas = {}
        for f in fracoes:
            detalhes[f] = man.em_aberto_por_fracao[f]
            dividas[f] = sum(detalhes[f].values(), Decimal("0"))
        return render_template("minha_fracao.html",
                               detalhes=detalhes,
                               fracoes=fracoes,
                               dividas=dividas,
                               caixa=man.caixa)
    finally:
        db.close()


@app.post("/fracao-ativa")
@login_obrigatorio
def mudar_fracao():
    fracao = request.form.get("fracao", "")
    db = Database(app.config["DB"])
    try:
        if fracao not in db.fracoes_de(session["username"]):
            abort(403)

    finally:
        db.close()

    session["fracao_ativa"] = fracao
    return redirect(url_for("inicio"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))


@app.template_filter("data_curta")
def data_curta(texto: str) -> str:
    d = date.fromisoformat(texto)
    return f"{d.day} {MESES[d.month - 1]}"
