from dataclasses import dataclass, field
from .tipo import Tipo
from decimal import Decimal, InvalidOperation
from .errors import ManagerError


@dataclass
class Movimento:
    data: str            # quando o dinheiro se moveu (escolhe o utilizador)
    tipo: Tipo
    ref: str
    fracao: str
    pessoa: str
    valor: Decimal
    descricao: str
    cobre: list[str] = field(default_factory=list)
    registado: str = ""  # quando foi lançado no programa (posto por _gravar)

    @classmethod
    def from_row(cls, row: dict, linha: int) -> "Movimento":
        try:
            m = cls(
                data=row["data"],
                tipo=Tipo(row["tipo"]),
                ref=row.get("ref", "") or "",
                fracao=row.get("fracao", "") or "",
                pessoa=row.get("pessoa", "") or "",
                valor=Decimal(row["valor"]),
                descricao=row.get("descricao", "") or "",
                cobre=[r for r in (row.get("cobre") or "").split(";") if r],
                registado=row.get("registado", "") or "",
            )
        except (KeyError, ValueError, InvalidOperation) as e:
            raise ManagerError(f"linha {linha} inválida: {e}") from e
        if not m.registado:
            raise ManagerError(f"linha {linha} inválida: "
                               "falta a data de registo")
        return m

    def to_row(self) -> dict:
        return {
            "data": self.data,
            "tipo": self.tipo.value,
            "ref": self.ref,
            "cobre": ";".join(self.cobre),
            "fracao": self.fracao,
            "pessoa": self.pessoa,
            "valor": str(self.valor),
            "descricao": self.descricao,
            "registado": self.registado,
        }

    def __str__(self) -> str:
        return (f"{self.data}  {self.tipo.value:<12} {self.ref:<12} "
                f"{self.fracao:<1} {self.pessoa:<8} {self.valor:>8.2f}€  "
                f"{self.descricao}")
