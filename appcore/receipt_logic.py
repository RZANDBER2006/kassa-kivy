# bestand: code/receipt_logic.py
from __future__ import annotations

from appcore.database import Database

def build_receipt_from_sale(db: Database, sale_id: int) -> str:
    sale = db.get_sale(sale_id)
    items = db.get_sale_items(sale_id)
    if sale is None:
        raise ValueError("Verkoop niet gevonden.")

    receipt_number = sale["receipt_number"] or str(sale["id"])
    lines = [
        "==============================",
        "         KASSABON             ",
        "==============================",
        f"Bonnummer: {receipt_number}",
        f"Datum:     {sale['created_at']}",
        f"Betaling:  {sale['payment_method']}",
        "------------------------------",
    ]

    total = 0.0
    for item in items:
        line_total = float(item["line_total"])
        total += line_total
        lines.append(str(item["product_name"]))
        lines.append(
            f"  {int(item['quantity'])} x € {float(item['unit_price']):.2f} = € {line_total:.2f}"
        )

    lines.append("------------------------------")
    lines.append(f"TOTAAL:    € {total:.2f}")

    if sale["payment_method"] == "Contant":
        lines.append(f"Ontvangen: € {float(sale['received_amount']):.2f}")
        lines.append(f"Wisselgeld: € {float(sale['change_amount']):.2f}")

    lines.extend(
        [
            "==============================",
            "Bedankt voor je aankoop",
            "==============================",
        ]
    )
    return "\n".join(lines)