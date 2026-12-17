import sqlite3
import re
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from .errors import ManagerError


SCHEMA = Path(__file__).parent / "schema.sql"
PASS_PATTERN = r"(?=.*[a-z])(?=.*[A-Z])(?=.*\d)(?=.*[!@$#%^&*()_+\-]).{8,}"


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
            raise ManagerError("login error.")
        if not re.fullmatch(PASS_PATTERN, password):
            raise ManagerError("password error.")

        h = generate_password_hash(password)
        cur = self.con.cursor()
        cur.execute(
            """
            """
        )

