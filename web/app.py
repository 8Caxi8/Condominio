from flask import (Flask, render_template,
                   request, session, redirect, url_for, abort)
from pathlib import Path
from decimal import Decimal
from condo.db import Database
from condo.manager import Manager
import os
from functools import wraps


RAIZ = Path(__file__).resolve().parent.parent   # .../Condominio
app = Flask(__name__)
app.config["FICHEIRO"] = Path(os.environ.get("CONDO_FICHEIRO",
                                             RAIZ / "db" / "movimentos.csv"))
app.config["DB"] = Path(os.environ.get("CONDO_DB", RAIZ / "db" / "fracoes.db"))
app.config["SECRET_KEY"] = os.environ["CONDO_SECRET_KEY"]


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
            initials_list = str(row["nome_comp"]).split(" ")
            session["initials"] = initials_list[0][0] + initials_list[-1][0]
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


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))
