from flask import Flask, render_template, request
from pathlib import Path
from condo.db import Database
from condo.manager import Manager
from condo.errors import ManagerError


RAIZ = Path(__file__).resolve().parent.parent   # .../Condominio
app = Flask(__name__)
app.config["FICHEIRO"] = RAIZ / "db" / "movimentos.csv"
app.config["DB"] = RAIZ / "db" / "fracoes.db"


@app.route("/")
def inicio():
    return render_template("inicio.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"]
        return f"Recebi o utilizador {username}"
    return render_template("login.html")


@app.route("/estado")
def estado():
    db = Database(app.config["DB"])
    try:
        man = Manager(app.config["FICHEIRO"], db)
        return render_template("estado.html", estado=man.status())
    finally:
        db.close()


@app.route("/movimentos")
def movimentos():
    db = Database(app.config["DB"])
    try:
        man = Manager(app.config["FICHEIRO"], db)
        return render_template("movimentos.html", movimentos=man.movements)
    finally:
        db.close()
