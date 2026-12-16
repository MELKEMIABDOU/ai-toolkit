"""Skill ADV (démo) : schéma d'un bon de commande. Les valeurs sont recopiées telles qu'écrites."""

from decimal import Decimal

from pydantic import BaseModel, Field

from ai_toolkit.core.numbers import parse_decimal_fr


class OrderLine(BaseModel):
    reference: str = Field(description="Référence de l'article, recopiée telle qu'écrite")
    description: str | None = Field(default=None, description="Libellé de l'article")
    quantity: str = Field(description="Quantité telle qu'écrite, sans calcul")
    unit_price: str = Field(description="Prix unitaire tel qu'écrit, avec sa devise")

    @property
    def quantity_value(self) -> Decimal:
        return parse_decimal_fr(self.quantity)

    @property
    def unit_price_value(self) -> Decimal:
        return parse_decimal_fr(self.unit_price)


class PurchaseOrder(BaseModel):
    customer: str = Field(description="Nom de l'entreprise cliente")
    order_number: str | None = Field(default=None, description="Numéro de commande")
    order_date: str | None = Field(default=None, description="Date telle qu'écrite")
    lines: list[OrderLine]
