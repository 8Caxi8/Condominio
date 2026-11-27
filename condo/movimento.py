from dataclasses import dataclass, field
from .tipo import Tipo
from decimal import Decimal, InvalidOperation
from .errors import ManagerError


@dataclass
class Movimento:
    data: str
    tipo: Tipo
    ref: str
    fracao: str
    pessoa: str
    valor: Decimal
    descricao: str
    cobre: list[str] = field(default_factory=list)

    @classmethod
    def from_row(cls, row: dict, linha: int) -> "Movimento":
        try:
            return cls(
                data=row["data"],
                tipo=Tipo(row["tipo"]),
                ref=row.get("ref", "") or "",
                fracao=row.get("fracao", "") or "",
                pessoa=row.get("pessoa", "") or "",
                valor=Decimal(row["valor"]),
                descricao=row.get("descricao", "") or "",
                cobre=[r for r in (row.get("cobre") or "").split(";") if r],
            )
        except (KeyError, ValueError, InvalidOperation) as e:
            raise ManagerError(f"linha {linha} inválida: {e}") from e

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
        }

    def __str__(self) -> str:
        return (f"{self.data}  {self.tipo.value:<12} {self.ref:<8} "
                f"{self.fracao:<1} {self.pessoa:<8} {self.valor:>8.2f}€  "
                f"{self.descricao:<1}")
