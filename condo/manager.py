import csv
from decimal import Decimal, ROUND_UP
from pathlib import Path
from .movimento import Movimento
from .errors import ManagerError
from .tipo import Tipo
from .db import Database
from datetime import date
import sys


CAMPOS = ["data", "tipo", "ref", "cobre", "fracao", "pessoa", "valor",
          "descricao"]
CENT = Decimal("0.01")
ZERO = Decimal("0")


class Manager:
    FRACOES = ["A", "B", "C", "D"]

    def __init__(self, path: Path, db: Database):
        self.db = db
        self.mov_path = path
        if not self.mov_path.exists() or self.mov_path.stat().st_size == 0:
            self._criar_se_nao_existir()
        self.import_data()
        self.setup_saldos()

    # ---------- check up ----------
    def _criar_se_nao_existir(self):
        print(f"Aviso: {self.mov_path} não existe (ou estava vazio);",
              "foi criado um ficheiro novo", file=sys.stderr)

        try:
            self.mov_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.mov_path, "w", encoding="utf-8", newline="") as f:
                csv.DictWriter(f, fieldnames=CAMPOS).writeheader()

        except OSError as e:
            raise ManagerError(
                f"não foi possível criar {self.mov_path}: {e}") from e

    def _validar_pessoa(self, username: str) -> str:
        row = self.db.pessoa(username)
        if row is None:
            validos = ", ".join(self.db.usernames()) or "nenhum"
            raise ManagerError(f"pessoa '{username}' não existe. "
                               f"Usernames válidos: {validos}")
        return row["username"]

    # ---------- leitura e escrita ----------

    def import_data(self):
        self.movements: list[Movimento] = []
        try:
            with open(self.mov_path, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != CAMPOS:
                    raise ManagerError(
                        f"cabeçalho esperado: {','.join(CAMPOS)}")
                for n, row in enumerate(reader, start=2):
                    self.movements.append(Movimento.from_row(row, n))
        except OSError as e:
            raise ManagerError(f"erro a ler {self.mov_path}: {e}") from e

    def _gravar(self, novos: list[Movimento]) -> None:
        with open(self.mov_path, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CAMPOS)
            writer.writerows(m.to_row() for m in novos)
        self.movements.extend(novos)
        self.setup_saldos()

    # ---------- saldos ----------

    def setup_saldos(self):
        """caixa: dinheiro do condomínio.
        cada_fracao: < 0 = a fração deve ao condomínio.
        cada_credor: > 0 = o condomínio deve à pessoa;
                     < 0 = a pessoa tem dinheiro do condomínio
                     (ex.: cêntimos do arredondamento)."""
        self.caixa = ZERO
        self.cada_fracao = {f: ZERO for f in self.FRACOES}
        self.cada_credor: dict[str, Decimal] = {}
        self.adiantamentos: dict[str, Movimento] = {}

        for m in self.movements:
            if m.tipo == Tipo.DESPESA:
                self.caixa -= m.valor
            elif m.tipo == Tipo.ADIANTAMENTO:
                self.adiantamentos[m.ref] = m
                self._credor(m.pessoa, m.valor)
            elif m.tipo == Tipo.COBRANCA:
                self.cada_fracao[m.fracao] -= m.valor
            elif m.tipo == Tipo.COMPENSACAO:
                # a fração de quem adiantou "paga" descontando no crédito
                self._credor(m.pessoa, -m.valor)
            elif m.tipo == Tipo.PAGAMENTO:
                self.cada_fracao[m.fracao] += m.valor
                if m.pessoa:   # dinheiro recebido por uma pessoa
                    self._credor(m.pessoa, -m.valor)
                else:          # dinheiro entrou na caixa
                    self.caixa += m.valor
            elif m.tipo == Tipo.REEMBOLSO:
                self.caixa -= m.valor
                self._credor(m.pessoa, -m.valor)

    def _credor(self, pessoa: str, valor: Decimal):
        self.cada_credor[pessoa] = self.cada_credor.get(pessoa, ZERO) + valor

    def ja_cobrado(self, ref: str) -> bool:
        return self.cobranca_de(ref) is not None

    def cobranca_de(self, ref: str) -> str | None:
        for m in self.movements:
            if m.tipo == Tipo.COBRANCA and ref in m.cobre:
                return m.ref

        return None

    def _estado_adiantamento(self, ref: str) -> str:
        cob = self.cobranca_de(ref)
        if cob is None:
            return "por cobrar"

        falta = self.em_aberto_cobranca(cob)
        if falta <= 0:
            return f"{cob} (paga)"
        return f"{cob} (faltam {falta:.2f} €)"

    def refs_por_cobrar(self) -> list[Movimento]:
        """Adiantamentos que ainda não têm cobrança"""
        return [m for m in self.adiantamentos.values()
                if not self.ja_cobrado(m.ref)]

    def em_aberto_cobranca(self, cob_ref: str) -> Decimal:
        """Quanto falta as frações pagarem de uma cobrança."""
        cobrado = sum((m.valor for m in self.movements
                       if m.tipo == Tipo.COBRANCA and m.ref == cob_ref), ZERO)
        pago = sum((m.valor for m in self.movements
                    if m.tipo == Tipo.PAGAMENTO and m.ref == cob_ref), ZERO)
        return cobrado - pago

    def devedores(self) -> dict[str, Decimal]:
        return {f: -s for f, s in self.cada_fracao.items() if s < 0}

    def _proxima_ref(self, prefixo: str) -> str:
        n = sum(1 for r in {m.ref for m in self.movements}
                if r.startswith(prefixo + "-"))
        return f"{prefixo}-{n + 1:03d}"

    # ---------- operações ----------

    def criar_adiantamento(self, pessoa: str, fracao: str, valor: Decimal,
                           descricao: str, data: str | None = None
                           ) -> list[Movimento]:
        self._validar_fracao(fracao)
        self._validar_valor(valor)
        pessoa = self._validar_pessoa(pessoa)
        self._validar_par_pessoa_fracao(pessoa, fracao)
        ref = self._proxima_ref("ADI")
        novos = [Movimento(data or date.today().isoformat(),
                 Tipo.ADIANTAMENTO, ref, fracao, pessoa,
                 valor, descricao)]
        self._gravar(novos)
        return novos

    def criar_cobranca(self, refs: list[str], valor: Decimal | None = None,
                       data: str | None = None) -> list[Movimento]:
        if not refs:
            raise ManagerError("indique pelo menos uma referência. \n"
                               + self._texto_refs_disponiveis())
        adiants = []
        for r in refs:
            if r not in self.adiantamentos:
                raise ManagerError(f"ref '{r}' não existe!\n"
                                   + self._texto_refs_disponiveis())
            if self.ja_cobrado(r):
                raise ManagerError(f"ref '{r}' já tem cobrança!\n"
                                   + self._texto_refs_disponiveis())
            adiants.append(self.adiantamentos[r])

        pessoas = {a.pessoa for a in adiants}
        fracoes = {a.fracao for a in adiants}
        if len(pessoas) != 1 or len(fracoes) != 1:
            raise ManagerError("as referências têm de ser da mesma pessoa "
                               "e da mesma fração")
        pessoa, frac_credor = pessoas.pop(), fracoes.pop()

        total = sum((a.valor for a in adiants), ZERO)
        if valor is None:
            valor = total
        if not (ZERO < valor <= total):
            raise ManagerError(f"valor {valor} incorrecto (máx. {total})")

        parte = self.dividir(valor, len(self.FRACOES))
        data = data or date.today().isoformat()
        cob_ref = self._proxima_ref("COB")
        descricao = "Rateio " + ", ".join(a.descricao for a in adiants)

        novos = []
        for f in self.FRACOES:
            credor = (f == frac_credor)
            novos.append(Movimento(
                data, Tipo.COMPENSACAO if credor else Tipo.COBRANCA,
                cob_ref, f, pessoa if credor else "", parte, descricao,
                cobre=list(refs)))
        self._gravar(novos)
        return novos

    def registar_pagamento(self,
                           fracao: str,
                           cob_ref: str,
                           valor: Decimal,
                           recebido_por: str = "",
                           data: str | None = None
                           ) -> list[Movimento]:
        self._validar_fracao(fracao)
        self._validar_valor(valor)
        pessoa = self._validar_pessoa(recebido_por) if recebido_por else ""
        if not any(m.ref == cob_ref and m.tipo == Tipo.COBRANCA
                   and m.fracao == fracao for m in self.movements):
            raise ManagerError(f"a fração {fracao} não tem a cobrança "
                               f"{cob_ref}")
        novos = [Movimento(data or date.today().isoformat(),
                 Tipo.PAGAMENTO, cob_ref, fracao,
                 pessoa, valor, "Pagamento")]
        self._gravar(novos)
        return novos

    def reembolsar(self, pessoa: str, valor: Decimal,
                   data: str | None = None) -> list[Movimento]:
        self._validar_valor(valor)
        pessoa = self._validar_pessoa(pessoa)
        if valor > self.caixa:
            raise ManagerError(f"caixa insuficiente ({self.caixa})")
        if valor > self.cada_credor.get(pessoa, ZERO):
            raise ManagerError(f"o condomínio só deve "
                               f"{self.cada_credor.get(pessoa, ZERO)} "
                               f"a {pessoa}")
        novos = [Movimento(data or date.today().isoformat(),
                 Tipo.REEMBOLSO, self._proxima_ref("REE"),
                 "", pessoa, valor, "Reembolso")]
        self._gravar(novos)
        return novos

    # ---------- auxiliares ----------

    @staticmethod
    def dividir(total: Decimal, n: int) -> Decimal:
        """Parte igual para cada fração, arredondada ao cêntimo para cima."""
        return (total / n).quantize(CENT, rounding=ROUND_UP)

    def _validar_fracao(self, fracao: str):
        if fracao not in self.FRACOES:
            raise ManagerError(f"fração {fracao} não existe")

    @staticmethod
    def _validar_valor(valor: Decimal):
        if valor <= ZERO:
            raise ManagerError("o valor tem de ser positivo")

    def _validar_par_pessoa_fracao(self, pessoa: str, fracao: str) -> None:
        fracoes_validas = self.db.fracoes_de(pessoa)
        if not fracoes_validas:
            raise ManagerError(f"O condómino '{pessoa}' não se encontra"
                               " registado em nenhuma fração")
        if fracao not in fracoes_validas:
            raise ManagerError(f"O condómino '{pessoa}' não se encontra"
                               f" registado na fração '{fracao}'.\n"
                               "--->frações válidas: "
                               f"{', '.join(fracoes_validas)}")

    def _texto_refs_disponiveis(self) -> str:
        livres = self.refs_por_cobrar()
        if not livres:
            return "Não há adiantamentos por cobrar"
        linhas = [f"   {m.ref}  {m.pessoa:<10} {m.valor:>8} €  {m.descricao}"
                  for m in livres]
        return "Referencias disponíveis:\n" + "\n".join(linhas)

    def status(self) -> dict:
        return {
            "caixa": self.caixa,
            "devedores": self.devedores(),
            "credores": dict(self.cada_credor),
        }
