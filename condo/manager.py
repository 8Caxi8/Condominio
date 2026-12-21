import csv
from decimal import Decimal, ROUND_UP
from pathlib import Path
from .movimento import Movimento
from .errors import ManagerError
from .tipo import Tipo
from .db import Database
from datetime import date, datetime
import sys


CAMPOS = ["data", "tipo", "ref", "cobre", "fracao", "pessoa", "valor",
          "descricao", "registado"]
CENT = Decimal("0.01")
ZERO = Decimal("0")


class Manager:
    FRACOES = ["A", "B", "C", "D"]
    FUNDO_PERC = Decimal("0.1")

    def __init__(self, path: Path, db: Database):
        self.db = db
        self.mov_path = path
        if not self.mov_path.exists() or self.mov_path.stat().st_size == 0:
            self._criar_se_nao_existir()
        self.import_data()
        self.setup_saldos()

    # ---------- check up ----------
    def _criar_se_nao_existir(self) -> None:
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

    def import_data(self) -> None:
        self.movements: list[Movimento] = []
        try:
            with open(self.mov_path, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                if reader.fieldnames != CAMPOS:
                    dica = ""
                    if reader.fieldnames == CAMPOS[:-1]:
                        dica = ("\nFicheiro no formato antigo: corra "
                                f"python3 -m condo.migrar {self.mov_path}")
                    raise ManagerError(
                        f"cabeçalho esperado: {','.join(CAMPOS)}{dica}")
                for n, row in enumerate(reader, start=2):
                    self.movements.append(Movimento.from_row(row, n))
        except OSError as e:
            raise ManagerError(f"erro a ler {self.mov_path}: {e}") from e

    def _gravar(self, novos: list[Movimento]) -> None:
        """Único sítio por onde passam os movimentos novos: é aqui que
        recebem a data de registo, que o utilizador nunca escolhe."""
        agora = datetime.now().isoformat(timespec="seconds")
        for m in novos:
            m.registado = agora
        with open(self.mov_path, "a", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CAMPOS)
            writer.writerows(m.to_row() for m in novos)
        self.movements.extend(novos)
        self.setup_saldos()

    # ---------- saldos ----------

    def setup_saldos(self) -> None:
        """caixa: dinheiro do condomínio.
        cada_fracao: < 0 = a fração deve ao condomínio.
        cada_credor: > 0 = o condomínio deve à pessoa;
                     < 0 = a pessoa tem dinheiro do condomínio
                     (ex.: cêntimos do arredondamento)."""
        self.caixa = ZERO
        self.fundo_reserva = ZERO
        self.cada_fracao = {f: ZERO for f in self.FRACOES}
        self.cada_credor: dict[str, Decimal] = {}
        self.adiantamentos: dict[str, Movimento] = {}
        # ADI liquidado -> ref que o liquidou (COB-xxx ou REE-xxx)
        self.liquidados: dict[str, str] = {}
        # cobrança/quota -> fração -> quanto falta pagar
        self.em_aberto: dict[str, dict[str, Decimal]] = {}
        self.em_aberto_por_fracao: dict[str, dict[str, Decimal]] = {}
        self.descricoes: dict[str, str] = {}

        for m in self.movements:
            if m.tipo == Tipo.DESPESA:
                self.caixa -= m.valor
            elif m.tipo == Tipo.ADIANTAMENTO:
                self.adiantamentos[m.ref] = m
                self._credor(m.pessoa, m.valor)
            elif m.tipo == Tipo.COBRANCA:
                self.cada_fracao[m.fracao] -= m.valor
                self._liquidar(m)
                self._em_aberto(m.ref, m.fracao, m.valor)
                self.descricoes.setdefault(m.ref, m.descricao)
            elif m.tipo == Tipo.COMPENSACAO:
                # a fração de quem adiantou "paga" descontando no crédito
                self._credor(m.pessoa, -m.valor)
            elif m.tipo == Tipo.PAGAMENTO:
                self.cada_fracao[m.fracao] += m.valor
                self._em_aberto(m.ref, m.fracao, -m.valor)
                if m.ref.startswith("QUO-"):
                    self.fundo_reserva += (
                        self.FUNDO_PERC * m.valor).quantize(CENT)
                if m.pessoa:   # dinheiro recebido por uma pessoa
                    self._credor(m.pessoa, -m.valor)
                else:          # dinheiro entrou na caixa
                    self.caixa += m.valor
            elif m.tipo == Tipo.REEMBOLSO:
                self.caixa -= m.valor
                self._credor(m.pessoa, -m.valor)
                self._liquidar(m)

        # só interessam as cobranças com algo por pagar
        self.em_aberto = {
            ref: {f: v for f, v in fracoes.items() if v > 0}
            for ref, fracoes in self.em_aberto.items()
            if any(v > 0 for v in fracoes.values())
        }
        self.em_aberto_por_fracao = {
            f: {ref: v[f] for ref, v in self.em_aberto.items()
                if f in v}
            for f in self.FRACOES
        }

    def _credor(self, pessoa: str, valor: Decimal) -> None:
        self.cada_credor[pessoa] = self.cada_credor.get(pessoa, ZERO) + valor

    def _liquidar(self, m: Movimento) -> None:
        """Marca os ADI cobertos por uma cobrança ou reembolso."""
        for r in m.cobre:
            self.liquidados.setdefault(r, m.ref)

    def _em_aberto(self, ref: str, fracao: str, valor: Decimal) -> None:
        fracoes = self.em_aberto.setdefault(ref, {})
        fracoes[fracao] = fracoes.get(fracao, ZERO) + valor

    def ja_cobrado(self, ref: str) -> bool:
        return ref in self.liquidados

    def cobranca_de(self, ref: str) -> str | None:
        return self.liquidados.get(ref)

    def _estado_adiantamento(self, ref: str) -> str:
        cob = self.cobranca_de(ref)
        if cob is None:
            return "por cobrar"

        falta = self.em_aberto_cobranca(cob)
        if falta <= ZERO:
            return f"{cob} (paga)"
        return f"{cob} (faltam {falta:.2f} €)"

    def refs_por_cobrar(self) -> list[Movimento]:
        """Adiantamentos ainda sem cobrança nem reembolso."""
        return [m for m in self.adiantamentos.values()
                if not self.ja_cobrado(m.ref)]

    def em_aberto_cobranca(self, cob_ref: str) -> Decimal:
        """Quanto falta as frações pagarem de uma cobrança."""
        return sum(self.em_aberto.get(cob_ref, {}).values(), ZERO)

    def devedores(self) -> dict[str, Decimal]:
        return {f: -s for f, s in self.cada_fracao.items() if s < 0}

    def _proxima_ref(self, prefixo: str) -> str:
        n = sum(1 for r in {m.ref for m in self.movements}
                if r.startswith(prefixo + "-"))
        return f"{prefixo}-{n + 1:03d}"

    def movimentos_da_fracao(self, fracao: str) -> list[Movimento]:
        movimentos = [
            m for m in self.movements if m.fracao == fracao
        ]
        return sorted(movimentos, key=lambda m: m.data, reverse=True)

    # ---------- operações ----------

    def criar_adiantamento(self, pessoa: str, fracao: str, valor: Decimal,
                           descricao: str, data: str | None = None
                           ) -> list[Movimento]:
        self._validar_fracao(fracao)
        self._validar_valor(valor)
        pessoa = self._validar_pessoa(pessoa)
        self._validar_par_pessoa_fracao(pessoa, fracao)
        ref = self._proxima_ref("ADI")
        novos = [Movimento(self._validar_data(data),
                 Tipo.ADIANTAMENTO, ref, fracao, pessoa,
                 valor, descricao)]
        self._gravar(novos)
        return novos

    def criar_cobranca(self, refs: list[str], valor: Decimal | None = None,
                       data: str | None = None) -> list[Movimento]:
        if not refs:
            raise ManagerError("indique pelo menos uma referência. \n"
                               + self._texto_refs_disponiveis())
        adiants = self._adiantamentos_livres(refs)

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
        data = self._validar_data(data)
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
        novos = [Movimento(self._validar_data(data),
                 Tipo.PAGAMENTO, cob_ref, fracao,
                 pessoa, valor, "Pagamento")]
        self._gravar(novos)
        return novos

    def reembolsar(self, refs: list[str], pessoa: str, valor: Decimal,
                   data: str | None = None) -> list[Movimento]:
        self._validar_valor(valor)
        pessoa = self._validar_pessoa(pessoa)

        if not refs:
            raise ManagerError("indique pelo menos uma referência. \n"
                               + self._texto_refs_disponiveis())

        adiants = self._adiantamentos_livres(refs)
        for a in adiants:
            if a.pessoa != pessoa:
                raise ManagerError(f"a ref '{a.ref}' é de {a.pessoa}, "
                                   f"não de {pessoa}")

        if valor > self.caixa:
            raise ManagerError(f"caixa insuficiente ({self.caixa})")
        if valor > self.cada_credor.get(pessoa, ZERO):
            raise ManagerError(f"o condomínio só deve "
                               f"{self.cada_credor.get(pessoa, ZERO)} "
                               f"a {pessoa}")
        novos = [Movimento(self._validar_data(data),
                 Tipo.REEMBOLSO, self._proxima_ref("REE"),
                 "", pessoa, valor, "Reembolso", cobre=list(refs))]
        self._gravar(novos)
        return novos

    def criar_quota(self, mes: str,
                    valor: Decimal,
                    data: str | None = None) -> list[Movimento]:
        try:
            d = datetime.strptime(mes, "%Y-%m")
        except ValueError as e:
            raise ManagerError(f"Quota '{mes}' com o formato errado. "
                               "Esperado: AAAA-MM") from e
        mes = d.strftime("%Y-%m")
        r = f"QUO-{mes}"

        if any(m.ref == r for m in self.movements):
            raise ManagerError(f"A quota '{mes}' já tem cobrança!")
        self._validar_valor(valor)
        data = self._validar_data(data)
        descricao = f"Cobrança da Quota de {mes}"

        novos = []
        for f in self.FRACOES:
            novos.append(Movimento(
                data, Tipo.COBRANCA,
                r, f, "", valor, descricao))
        self._gravar(novos)
        return novos

    # ---------- auxiliares ----------

    @staticmethod
    def dividir(total: Decimal, n: int) -> Decimal:
        """Parte igual para cada fração, arredondada ao cêntimo para cima."""
        return (total / n).quantize(CENT, rounding=ROUND_UP)

    @staticmethod
    def _validar_data(data: str | None) -> str:
        """Data do movimento: hoje por omissão; AAAA-MM-DD; nunca no futuro."""
        if data is None:
            return date.today().isoformat()
        try:
            d = datetime.strptime(data, "%Y-%m-%d").date()
        except ValueError as e:
            raise ManagerError(f"data '{data}' inválida. "
                               "Esperado: AAAA-MM-DD") from e
        if d > date.today():
            raise ManagerError(f"data '{data}' está no futuro")
        return d.isoformat()

    def _validar_fracao(self, fracao: str) -> None:
        if fracao not in self.FRACOES:
            raise ManagerError(f"fração {fracao} não existe")

    @staticmethod
    def _validar_valor(valor: Decimal) -> None:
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
        linhas = [f"   {m.ref}  {m.pessoa:<10} {m.valor:>8.2f} €  "
                  f"{m.descricao}" for m in livres]
        return "Referências disponíveis:\n" + "\n".join(linhas)

    def _adiantamentos_livres(self, refs: list[str]) -> list[Movimento]:
        adiants = []
        for r in refs:
            if r not in self.adiantamentos:
                raise ManagerError(f"ref '{r}' não existe!\n"
                                   + self._texto_refs_disponiveis())
            if self.ja_cobrado(r):
                raise ManagerError(f"ref '{r}' já está liquidada "
                                   f"({self.cobranca_de(r)})!\n"
                                   + self._texto_refs_disponiveis())
            adiants.append(self.adiantamentos[r])

        return adiants

    def status(self) -> dict:
        return {
            "caixa": self.caixa,
            "reserva": self.fundo_reserva,
            "devedores": self.devedores(),
            "credores": dict(self.cada_credor),
            "por_liquidar": self.refs_por_cobrar(),
            "em_aberto": {ref: dict(fr) for ref, fr in self.em_aberto.items()},
        }
