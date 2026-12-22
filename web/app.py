from flask import (Flask, render_template,
                   request, session, redirect, url_for, abort, g, flash)
from flask_wtf.csrf import CSRFProtect, CSRFError
from pathlib import Path
from decimal import Decimal
from dotenv import load_dotenv
from condo.db import Database
from condo.manager import Manager, ManagerError
import os
from functools import wraps
import sys
from datetime import date

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
MESES = ["jan", "fev", "mar", "abr", "mai", "jun",
         "jul", "ago", "set", "out", "nov", "dez"]
RAIZ = Path(__file__).resolve().parent.parent   # .../Condominio
app = Flask(__name__)
app.config["FICHEIRO"] = Path(os.environ.get("CONDO_FICHEIRO",
                                             RAIZ / "db" / "movimentos.csv"))
app.config["DB"] = Path(os.environ.get("CONDO_DB", RAIZ / "db" / "fracoes.db"))
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("CONDO_HTTPS") == "1"
try:
    app.config["SECRET_KEY"] = os.environ["CONDO_SECRET_KEY"]
except KeyError:
    print("Faltou criar o segredo 'CONDO_SECRET_KEY'", file=sys.stderr)
    sys.exit(1)
csrf = CSRFProtect(app)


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


def get_db() -> Database:
    if "db" not in g:
        g.db = Database(app.config["DB"])
    return g.db


def get_man() -> Manager:
    if "man" not in g:
        g.man = Manager(app.config["FICHEIRO"], get_db())
    return g.man


@app.before_request
def confirmar_sessao():
    pessoa_id = session.get("pessoa_id")
    if pessoa_id is None:
        return

    row = get_db().ler_conta(pessoa_id)
    if row is None or row["username"] != session.get("username"):
        session.clear()
        return

    session["papel"] = row["papel"]
    session["nome_curto"] = row["nome_curto"]

@app.teardown_appcontext
def fechar_db(exc: BaseException | None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


@app.context_processor
def dados_comuns():
    db = get_db()
    andares = db.andares()
    dados = {"andares": andares}
    if "username" in session:
        man = get_man()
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


@app.route("/")
def inicio():
    return render_template("inicio.html")


@app.route("/convite/<token>", methods=["GET", "POST"])
def convite(token: str):
    db = get_db()
    dados = db.ler_convite(token)
    if dados is None:
        return render_template("convite_invalido.html"), 404

    if request.method == "GET":
        return render_template("convite.html", dados=dados)

    login = request.form.get("login", "")
    password = request.form.get("password", "")
    if password != request.form.get("confirmacao", ""):
        return render_template("convite.html",
                               dados=dados,
                               erro="As Palavras-passe não coincidem.",
                               login=login)
    try:
        db.aceitar_convite(token, login, password)

    except ManagerError as e:
        return render_template("convite.html",
                               dados=dados,
                               erro=str(e),
                               login=login)

    return redirect(url_for("conta_criada"))


@app.route("/conta-criada")
def conta_criada():
    return render_template("conta_criada.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = get_db()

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

    return render_template("login.html")


@app.route("/estado")
@login_obrigatorio
@admin_obrigatorio
def estado():
    man = get_man()
    return render_template("estado.html", estado=man.status())


@app.route("/movimentos")
@login_obrigatorio
@admin_obrigatorio
def movimentos():
    man = get_man()
    return render_template("movimentos.html", movimentos=man.movements)


@app.route("/minha-fracao")
@login_obrigatorio
def minha_fracao():
    db = get_db()
    man = get_man()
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


@app.post("/fracao-ativa")
@login_obrigatorio
def mudar_fracao():
    fracao = request.form.get("fracao", "")
    db = get_db()
    if fracao not in db.fracoes_de(session["username"]):
        abort(403)

    session["fracao_ativa"] = fracao
    return redirect(url_for("inicio"))


@app.route("/conta")
@login_obrigatorio
def conta():
    return redirect(url_for("conta_seguranca"))


@app.route("/conta/seguranca")
@login_obrigatorio
def conta_seguranca():
    return render_template("conta_seguranca.html")


@app.post("/conta/palavra-passe")
@login_obrigatorio
def alterar_palavra_passe():
    atual = request.form.get("atual", "")
    nova = request.form.get("nova", "")
    confirmacao = request.form.get("confirmacao", "")

    if nova != confirmacao:
        flash("As palavras-passe novas não coincidem.", "erro")
        return redirect(url_for("conta_seguranca"))

    try:
        get_db().alterar_password(session["pessoa_id"], atual, nova)
    except ManagerError as e:
        flash(str(e), "erro")
    else:
        flash("Palavra-passe alterada.", "sucesso")

    return redirect(url_for("conta_seguranca"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("inicio"))


@app.errorhandler(403)
def sem_permissao(e):
    return render_template("erro.html",
                           titulo="Acesso negado",
                           mensagem="Não tens permissão para ver esta página."
                           ), 403


@app.errorhandler(404)
def nao_encontrado(e):
    return render_template("erro.html",
                           titulo="Página não encontrada",
                           mensagem="O endereço que abriste não existe."), 404


@app.errorhandler(500)
def erro_inesperado(e):
    return render_template("erro.html",
                           titulo="Erro inesperado",
                           mensagem="Ocorreu um erro inesperado. "
                           "Tenta novamente daqui a pouco."), 500


@app.errorhandler(CSRFError)
def csrf_invalido(e):
    return render_template("erro.html",
                           titulo="Sessão expirada",
                           mensagem="O formulário expirou. Volta atrás, "
                                    "recarrega a página e tenta outra vez."
                           ), 400


@app.template_filter("data_curta")
def data_curta(texto: str) -> str:
    d = date.fromisoformat(texto)
    return f"{d.day} {MESES[d.month - 1]}"
