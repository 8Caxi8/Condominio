import sqlite3
from pathlib import Path

from .errors import ManagerError


SCHEMA = Path(__file__).parent / "schema.sql"


class Database:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.con = sqlite3.connect(path)
        except sqlite3.Error as e:
            raise ManagerError(f"não foi possivel abrir {path}: {e}") from e
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA.read_text(encoding="utf-8"))

    def close(self):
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
