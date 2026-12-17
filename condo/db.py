import sqlite3
import re
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from .errors import ManagerError
from datetime import datetime


SCHEMA = Path(__file__).parent / "schema.sql"


class Database:
    def __init__(self, path: Path):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.con = sqlite3.connect(path)
            self.con.row_factory = sqlite3.Row
            self.con.execute("PRAGMA foreign_keys = ON")
            self.con.executescript(SCHEMA.read_text(encoding="utf-8"))
        except (sqlite3.Error, OSError) as e:
            self.close()
            raise ManagerError(f"não foi possivel abrir {path}: {e}") from e

    def close(self):
        if hasattr(self, "con"):
            self.con.close()

    def pessoa(self, username: str) -> sqlite3.Row | None:
        cur = self.con.execute(
            "SELECT * FROM pessoas WHERE username = ?", (username,)
        )
        return cur.fetchone()

    def usernames(self) -> list[str]:
        cur = self.con.execute(
            "SELECT username FROM pessoas ORDER BY username"
        )
        return [linha["username"] for linha in cur]

    def fracoes_de(self, username: str) -> list[str]:
        cur = self.con.execute(
            """
            SELECT pf.fracao
            FROM pessoa_fracao AS pf
            JOIN pessoas AS p ON p.id = pf.pessoa_id
            WHERE p.username = ?
            ORDER BY pf.fracao
            """, (username,)
        )
        return [linha["fracao"] for linha in cur]

    def criar_conta(self, pessoa_id: int, login: str,
                    password: str, papel: str = "condomino") -> None:
        if not re.fullmatch(r"[a-zA-Z0-9._-]{3,30}", login):
            raise ManagerError("O login deve ter 3 a 30 caracteres: "
                               "letras, números, '.' '_' ou '-'")
        if len(password) < 10:
            raise ManagerError("A palavra-passe deve ter "
                               "pelo menos 10 caracteres")

        h = generate_password_hash(password)
        now = datetime.now().isoformat(timespec="seconds")
        try:
            self.con.execute(
                """
                INSERT INTO contas
                (pessoa_id, login, password_hash, papel, criada)
                VALUES (?, ?, ?, ?, ?)
                """, (pessoa_id, login, h, papel, now)
            )
            self.con.commit()
        except sqlite3.IntegrityError as e:
            raise ManagerError(f"Erro ao criar o utilizador: {e}") from e

    def verificar_login(self, login: str, password: str) -> sqlite3.Row | None:
        cur = self.con.execute(
            """
            SELECT p.id, p.username, p.nome_curto,
            p.nome_comp, c.papel, c.password_hash
            FROM contas AS c
            JOIN pessoas AS p ON p.id = c.pessoa_id
            WHERE c.login = ? OR p.email = ?
            """, (login, login)
        )
        row = cur.fetchone()
        if (row is None or
           not check_password_hash(row["password_hash"], password)):
            return None
        return row

    def andares(self) -> dict[str, str]:
        cur = self.con.execute(
            """
            SELECT letra, andar
            FROM fracoes
            ORDER BY letra
            """
        )
        return {row["letra"]: row["andar"] for row in cur}
