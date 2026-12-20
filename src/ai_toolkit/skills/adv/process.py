"""Skill ADV (démo) : traiter un bon de commande. Le LLM recopie, le code calcule."""

from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

from ai_toolkit.core.ports.llm import StructuredLLM
from ai_toolkit.harness.builtin import ReadFileArgs, make_read_file
from ai_toolkit.harness.tools import Tool
from ai_toolkit.skills.adv.extract import extract_purchase_order
from ai_toolkit.skills.adv.schema import PurchaseOrder


def euros(value: Decimal) -> str:
    """1234.5 → « 1 234,50 € »."""
    return f"{value:,.2f} €".replace(",", " ").replace(".", ",")


def order_summary(order: PurchaseOrder) -> str:
    """Résumé chiffré, calculé en Decimal. Un nombre illisible est signalé, pas deviné."""
    number, date = order.order_number or "à vérifier", order.order_date or "à vérifier"
    lines = [f"Client : {order.customer or 'à vérifier'}", f"Commande : {number}, date : {date}"]
    total = Decimal(0)
    to_check = []
    for line in order.lines:
        try:
            amount = line.quantity_value * line.unit_price_value
        except ValueError:
            to_check.append(line.reference)
            lines.append(f"- {line.reference} : {line.quantity} x {line.unit_price} = à vérifier")
            continue
        total += amount
        lines.append(f"- {line.reference} : {line.quantity} x {line.unit_price} = {euros(amount)}")
    lines.append(f"Total HT (avant remise éventuelle) : {euros(total)}")
    if to_check:
        lines.append(f"À vérifier (nombre illisible) : {', '.join(to_check)}")
    return "\n".join(lines)


class ProcessOrderArgs(BaseModel):
    path: str = Field(description="Chemin du bon de commande, relatif au dossier de travail")


def make_process_order_tool(llm: StructuredLLM, root: Path) -> Tool:
    read = make_read_file(root).func  # même vérification de sécurité que read_file

    def process_order(args: ProcessOrderArgs) -> str:
        document = read(ReadFileArgs(path=args.path))
        return order_summary(extract_purchase_order(llm, document))

    return Tool(
        name="process_order",
        description=(
            "Traite un bon de commande du dossier de travail : extrait le client, les lignes "
            "et calcule le total HT. À utiliser pour toute demande de traitement d'une commande."
        ),
        args_model=ProcessOrderArgs,
        func=process_order,
    )
