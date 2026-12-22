import sqlite3
import re
import secrets
import hashlib
from pathlib import Path
from werkzeug.security import generate_password_hash, check_password_hash
from .errors import ManagerError
from datetime import datetime, timedelta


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

    def ler_conta(self, pessoa_id: int) -> sqlite3.Row | None:
        cur = self.con.execute(
            """
            SELECT p.username, p.nome_curto, c.papel
            FROM contas AS c JOIN pessoas AS p ON p.id = c.pessoa_id
            WHERE c.pessoa_id = ?
            """, (pessoa_id,)
        )

        return cur.fetchone()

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
        self._validar_conta(login, password)

        with self.con:
            self._inserir_conta(pessoa_id, login, password, papel)

    def _validar_conta(self, login: str, password: str) -> None:
        if not re.fullmatch(r"[a-zA-Z0-9._-]{3,30}", login):
            raise ManagerError("O login deve ter 3 a 30 caracteres: "
                               "letras, números, '.' '_' ou '-'")

        self._validar_password(password)

    @staticmethod
    def _validar_password(password: str) -> None:
        if len(password) < 10:
            raise ManagerError("A palavra-passe deve ter "
                               "pelo menos 10 caracteres")

    def _inserir_conta(self,
                       pessoa_id: int,
                       login: str,
                       password: str,
                       papel: str) -> None:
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

    def alterar_password(self, pessoa_id: int, atual: str, nova: str) -> None:
        row = self.con.execute(
            "SELECT password_hash FROM contas WHERE pessoa_id = ?",
            (pessoa_id,)
        ).fetchone()

        if (row is None or
           not check_password_hash(row["password_hash"], atual)):
            raise ManagerError("A palavra-passe atual está errada.")

        self._validar_password(nova)

        with self.con:
            self.con.execute(
                """
                UPDATE contas SET password_hash = ? WHERE pessoa_id = ?
                """, (generate_password_hash(nova), pessoa_id)
            )

    def criar_convite(self, pessoa_id: int, dias: int = 7) -> str:
        row = self.con.execute(
            "SELECT 1 FROM contas WHERE pessoa_id = ?",
            (pessoa_id,)
        ).fetchone()
        if row is not None:
            raise ManagerError("Erro ao criar o convite para o "
                               f"utilizador {pessoa_id}: "
                               "O utilizador já tem conta!")

        token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(token)

        agora = datetime.now()
        criado = agora.isoformat(timespec="seconds")
        expira = (agora + timedelta(
            days=dias)).isoformat(timespec="seconds")

        try:
            with self.con:
                self.con.execute(
                    """
                    UPDATE convites SET expira = ? WHERE pessoa_id = ?
                    AND usado IS NULL
                    """,
                    (criado, pessoa_id)
                )
                self.con.execute(
                    """
                    INSERT INTO convites
                    (token_hash, pessoa_id, criado, expira)
                    VALUES (?, ?, ?, ?)
                    """, (token_hash, pessoa_id, criado, expira)
                )
        except sqlite3.IntegrityError as e:
            raise ManagerError("Erro ao criar o convite para o "
                               f"utilizador {pessoa_id}: {e}") from e

        return token

    def ler_convite(self, token: str) -> sqlite3.Row | None:
        agora = datetime.now().isoformat(timespec="seconds")
        cur = self.con.execute(
            """
            SELECT p.id, p.nome_comp, p.nome_curto, p.email
            FROM pessoas AS p
            JOIN convites AS cv ON cv.pessoa_id = p.id
            WHERE cv.token_hash = ? AND cv.usado IS NULL AND cv.expira > ?
            """, (self._hash_token(token), agora)
        )

        return cur.fetchone()

    def aceitar_convite(self, token: str, login: str, password: str) -> int:
        convite = self.ler_convite(token)
        if convite is None:
            raise ManagerError("Convite inválido ou expirado.")

        self._validar_conta(login, password)

        pessoa_id = convite["id"]
        with self.con:
            self._inserir_conta(pessoa_id, login, password, "condomino")
            cur = self.con.execute(
                """
                UPDATE convites SET usado = ?
                WHERE token_hash = ? AND usado IS NULL
                """, (datetime.now().isoformat(timespec="seconds"),
                      self._hash_token(token))
            )

            if cur.rowcount != 1:
                raise ManagerError("Este convite já foi usado.")

        return pessoa_id

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def andares(self) -> dict[str, str]:
        cur = self.con.execute(
            """
            SELECT letra, andar
            FROM fracoes
            ORDER BY letra
            """
        )
        return {row["letra"]: row["andar"] for row in cur}

    def exigir_pessoa(self, username: str) -> sqlite3.Row:
        row = self.pessoa(username)
        if row is None:
            validos = ", ".join(self.usernames()) or "nenhum"
            raise ManagerError(f"pessoa '{username}' não existe. "
                               f"Usernames válidos: {validos}")
        return row
