# bestand: appcore/screens/report_screen.py
from __future__ import annotations

import csv
import sys
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Any

from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.screenmanager import Screen

from app_config import EXPORT_DIR, LOGO_FILE, REPORT_DIR, is_tip_name
from appcore.database import Database

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    REPORTLAB_AVAILABLE = True
except Exception:
    REPORTLAB_AVAILABLE = False

REPORT_TYPES = [
    "Verkoop per artikel",
    "Inkoop",
    "Winst/marge",
    "Maandoverzicht",
    "Vergelijking perioden",
    "Overzicht per maand/jaar",
    "Voorraad",
]
COMPARE_TYPES = {"Vergelijking perioden", "Overzicht per maand/jaar"}


def _euro(value: float) -> str:
    return f"€ {value:.2f}"


def _pct_change(old: float, new: float) -> str:
    if abs(old) < 0.005:
        return "nieuw" if abs(new) >= 0.005 else "-"
    return f"{(new - old) / abs(old) * 100:+.1f}%"


class ReportScreen(Screen):
    report_types = REPORT_TYPES
    report_type = StringProperty("Verkoop per artikel")
    report_date_from = StringProperty(datetime.now().strftime("%Y-%m-01"))
    report_date_to = StringProperty(datetime.now().strftime("%Y-%m-%d"))
    # Periode B voor "Vergelijking perioden"
    compare_date_from = StringProperty("")
    compare_date_to = StringProperty("")
    group_by = StringProperty("Artikel")
    metric = StringProperty("Omzet")
    interval = StringProperty("Maand")
    pin_fee_text = StringProperty("")
    status_text = StringProperty("Kies een rapport en klik op Genereer.")
    report_title_text = StringProperty("")
    report_totals_text = StringProperty("")

    def __init__(self, db: Database, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.db = db
        self.pin_fee_text = f"{self.db.get_pin_fee_pct():g}"
        Clock.schedule_once(lambda _dt: self.generate_report(), 0)

    def save_pin_fee_pct(self, text: str) -> None:
        raw = (text or "").strip().replace(",", ".")
        if not raw:
            return
        try:
            self.db.set_pin_fee_pct(float(raw))
        except ValueError as exc:
            self.status_text = str(exc) if "Pinkosten" in str(exc) else "Ongeldig percentage pinkosten."
            return
        self.status_text = (
            f"Pinkosten ingesteld op {float(raw):g}%. Dit geldt voor nieuwe verkopen; "
            "bestaande verkopen houden hun berekende pinkosten."
        )

    @staticmethod
    def _validate_date(value: str, label: str) -> str:
        clean = value.strip()
        try:
            datetime.strptime(clean, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError(f"{label}: gebruik het formaat JJJJ-MM-DD, bijv. 2026-07-01.") from exc
        return clean

    def _validated_range(self, date_from: str, date_to: str, label: str = "") -> tuple[str, str]:
        prefix = f"{label} " if label else ""
        start = self._validate_date(date_from, f"{prefix}Van datum".strip())
        end = self._validate_date(date_to, f"{prefix}Tot datum".strip())
        if end < start:
            raise ValueError(f"{prefix}Tot datum ligt voor Van datum.".strip())
        return start, end

    def on_pre_enter(self, *args: Any) -> None:
        self.generate_report()

    def get_margin_report_monthly(
        self,
        date_from: str,
        date_to: str,
    ) -> list[sqlite3.Row]:
        start_at, end_at = self.db._date_range_bounds(date_from, date_to)

        return self.db.conn.execute(
            """
            SELECT
                strftime('%Y-%m', s.created_at) AS sale_month,
                p.name AS product_name,
                COALESCE(SUM(si.quantity), 0) AS quantity_sold,
                COALESCE(SUM(si.line_total), 0) AS revenue,
                COALESCE(SUM(si.line_profit), 0) AS profit
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            LEFT JOIN products p ON p.id = si.product_id
            WHERE s.created_at >= ? AND s.created_at <= ?
            GROUP BY sale_month, p.id, p.name
            ORDER BY sale_month ASC, quantity_sold DESC
            """,
            (start_at, end_at),
        ).fetchall()

    def _get_last_report_export_dir(self) -> Path:
            saved_dir = self.db.get_setting("last_report_export_dir", "").strip()
            if saved_dir:
                saved_path = Path(saved_dir)
                if saved_path.exists() and saved_path.is_dir():
                    return saved_path
            return Path.home()

    def _pick_windows_report_export_file(self, suffix: str, report_type: str) -> Path | None:
        from tkinter import Tk, filedialog

        initial_dir = self._get_last_report_export_dir()
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_report_type = str(report_type).lower().replace("/", "-").replace(" ", "_")
        default_name = f"{safe_report_type}_{timestamp}{suffix}"

        picker_root = Tk()
        picker_root.withdraw()
        picker_root.attributes("-topmost", True)

        try:
            selected_file = filedialog.asksaveasfilename(
                title="Kies waar je rapport wilt opslaan",
                initialdir=str(initial_dir),
                initialfile=default_name,
                defaultextension=suffix,
                filetypes=[
                    ("PDF bestanden", "*.pdf") if suffix == ".pdf" else ("CSV bestanden", "*.csv"),
                    ("Alle bestanden", "*.*"),
                ],
            )
        finally:
            picker_root.destroy()

        if not selected_file:
            return None

        selected_path = Path(selected_file)
        self.db.set_setting("last_report_export_dir", str(selected_path.parent))
        return selected_path

    def _make_table_cell(
        self,
        text: str,
        width: int,
        *,
        bold: bool = False,
        halign: str = "left",
        height: int = 36,
    ) -> Label:
        return Label(
            text=text,
            size_hint=(None, None),
            width=width,
            height=height,
            bold=bold,
            halign=halign,
            valign="middle",
            text_size=(width - dp(10), None),
            shorten=True,
            shorten_from="right",
        )

    def _render_table(self, headers: list[str], rows: list[list[str]]) -> None:
        table: GridLayout = self.ids.report_table
        table.clear_widgets()
        table.cols = 1

        if not headers:
            return

        col_widths: list[int] = []
        for index, header in enumerate(headers):
            if index == 0 and header != "Maand":
                col_widths.append(int(dp(260)))
            else:
                col_widths.append(int(dp(110)))

        total_width = sum(col_widths)

        header_row = GridLayout(
            cols=len(headers),
            size_hint=(None, None),
            width=total_width,
            height=dp(40),
            spacing=dp(2),
        )
        for index, header in enumerate(headers):
            header_row.add_widget(
                self._make_table_cell(
                    header,
                    col_widths[index],
                    bold=True,
                    halign="left" if index == 0 else "right",
                    height=int(dp(40)),
                )
            )
        table.add_widget(header_row)

        for row_data in rows:
            row = GridLayout(
                cols=len(headers),
                size_hint=(None, None),
                width=total_width,
                height=dp(34),
                spacing=dp(2),
            )
            for index, value in enumerate(row_data):
                row.add_widget(
                    self._make_table_cell(
                        value,
                        col_widths[index],
                        halign="left" if index == 0 else "right",
                        height=int(dp(34)),
                    )
                )
            table.add_widget(row)

        table.width = total_width
        table.height = table.minimum_height

    def _date_range_is_more_than_one_month(self, date_from: str, date_to: str) -> bool:
        try:
            start = datetime.strptime(date_from.strip(), "%Y-%m-%d")
            end = datetime.strptime(date_to.strip(), "%Y-%m-%d")
        except ValueError:
            return False

        return (end.year, end.month) > (start.year, start.month)

    def _get_report_payload(self) -> tuple[str, list[str], list[list[str]], str, str]:
        report_type = str(self.report_type)
        if report_type == "Voorraad":
            date_from = self.report_date_from.strip()
            date_to = self.report_date_to.strip()
        else:
            date_from, date_to = self._validated_range(
                self.report_date_from, self.report_date_to
            )
        period_title = f"{date_from} t/m {date_to}"

        if report_type == "Verkoop per artikel":
            rows = self.db.get_sales_report_per_product_range(date_from, date_to)
            headers = ["Artikel", "Aantal", "Omzet", "Winst"]

            data_rows = []
            total_qty = 0
            total_revenue = 0.0
            total_profit = 0.0

            for row in rows:
                qty = int(row["quantity_sold"])
                revenue = float(row["revenue"])
                profit = float(row["profit"])

                total_qty += qty
                total_revenue += revenue
                total_profit += profit

                data_rows.append(
                    [
                        str(row["product_name"]),
                        str(qty),
                        f"€ {revenue:.2f}",
                        f"€ {profit:.2f}",
                    ]
                )

            totals = (
                f"Totaal aantal: {total_qty}\n"
                f"Totaal omzet: € {total_revenue:.2f}\n"
                f"Totaal winst: € {total_profit:.2f}"
            )

        elif report_type == "Inkoop":
            rows = self.db.get_purchase_report_range(date_from, date_to)

            headers = ["Artikel", "Aantal", "Inkoop", "Statiegeld"]
            data_rows = []
            total_qty = 0
            total_purchase = 0.0
            total_deposit = 0.0

            for row in rows:
                qty = int(row["quantity_bought"])
                purchase_total = float(row["purchase_total"])
                deposit_total = float(row["deposit_total"])
                total_qty += qty
                total_purchase += purchase_total
                total_deposit += deposit_total

                data_rows.append(
                    [
                        str(row["product_name"]),
                        str(qty),
                        _euro(purchase_total),
                        _euro(deposit_total),
                    ]
                )

            costs = self.db.get_period_costs(date_from, date_to)
            totals = (
                f"Totaal aantal: {total_qty}\n"
                f"Totaal inkoop: € {total_purchase:.2f}\n"
                f"Statiegeld betaald: € {total_deposit:.2f}\n"
                f"Statiegeld terugontvangen: € {costs['deposit_returned']:.2f}\n"
                f"Statiegeld niet terug: € {total_deposit - costs['deposit_returned']:.2f}"
            )

        elif report_type == "Winst/marge":
            rows = self.db.get_margin_report_range(
                date_from,
                date_to,
            )

            headers = ["Artikel", "Aantal", "Omzet", "Inkoop", "Winst", "Marge %"]
            data_rows = []
            total_revenue = 0.0
            total_cost = 0.0
            total_profit = 0.0
            total_qty = 0
            tip_total = self.db.get_tip_total(date_from, date_to)
            rows = [row for row in rows if not is_tip_name(str(row["product_name"]))]

            for row in rows:
                qty = int(row["quantity_sold"])
                total_qty += qty

                revenue = float(row["revenue"])
                cost_total = float(row["cost_total"])
                profit = float(row["profit"])
                margin_pct = (profit / revenue * 100.0) if revenue > 0 else 0.0

                total_revenue += revenue
                total_cost += cost_total
                total_profit += profit

                data_rows.append(
                    [
                        str(row["product_name"]),
                        str(qty),
                        f"€ {revenue:.2f}",
                        f"€ {cost_total:.2f}",
                        f"€ {profit:.2f}",
                        f"{margin_pct:.1f}%",
                    ]
                )

            total_purchase_booked = self.db.get_total_purchase_booked_range(
                date_from,
                date_to,
            )

            purchase_difference = total_purchase_booked - total_cost

            total_margin_pct = (
                total_profit / total_revenue * 100.0
                if total_revenue > 0
                else 0.0
            )

            unique_products = len(rows)

            payment_summary = self.db.get_payment_summary_range(
                date_from,
                date_to,
            )

            total_receipts = (
                int(payment_summary["Pin"]["count"])
                + int(payment_summary["Contant"]["count"])
            )

            if self._date_range_is_more_than_one_month(
                date_from,
                date_to,
            ):
                data_rows = self._build_monthly_margin_rows(
                    date_from,
                    date_to,
                )

            costs = self.db.get_period_costs(date_from, date_to)
            deposit_not_returned = costs["deposit_paid"] - costs["deposit_returned"]
            net_profit = total_profit + tip_total - costs["pin_fee"] - deposit_not_returned
            revenue_incl_tip = total_revenue + tip_total
            net_margin_pct = net_profit / revenue_incl_tip * 100.0 if revenue_incl_tip > 0 else 0.0

            totals = (
                f"=== VERKOOP ===\n"
                f"Aantal bonnen: {total_receipts}\n"
                f"Aantal verkochte artikelen: {total_qty}\n"
                f"Aantal verschillende artikelen: {unique_products}\n\n"

                f"Omzet artikelen: € {total_revenue:.2f}\n"
                f"Inkoop verkochte artikelen: € {total_cost:.2f}\n"
                f"Brutowinst artikelen: € {total_profit:.2f}\n"
                f"Gemiddelde marge (bruto): {total_margin_pct:.1f}%\n\n"

                f"=== FOOI ===\n"
                f"Fooi ontvangen: € {tip_total:.2f}\n"
                f"Totaal ontvangen (artikelen + fooi): € {revenue_incl_tip:.2f}\n\n"

                f"=== KOSTEN ===\n"
                f"Pinkosten: € {costs['pin_fee']:.2f}\n"
                f"Statiegeld betaald: € {costs['deposit_paid']:.2f}\n"
                f"Statiegeld terugontvangen: € {costs['deposit_returned']:.2f}\n"
                f"Statiegeld niet terug: € {deposit_not_returned:.2f}\n"
                f"Nettowinst (incl. fooi): € {net_profit:.2f}\n"
                f"Nettomarge: {net_margin_pct:.1f}%\n\n"

                f"=== VOORRAAD ===\n"
                f"Totaal geboekte inkoop: € {total_purchase_booked:.2f}\n"
                f"Nog niet verkochte voorraad (inkoopwaarde): € {purchase_difference:.2f}\n\n"

                f"=== BETALINGEN ===\n"
                f"PIN\n"
                f"Bonnen: {int(payment_summary['Pin']['count'])}\n"
                f"Omzet: € {payment_summary['Pin']['amount']:.2f}\n\n"

                f"Contant\n"
                f"Bonnen: {int(payment_summary['Contant']['count'])}\n"
                f"Omzet: € {payment_summary['Contant']['amount']:.2f}\n"
            )

        elif report_type == "Maandoverzicht":
            headers, data_rows, totals = self._build_monthly_overview(date_from, date_to)

        elif report_type == "Vergelijking perioden":
            compare_from, compare_to = self._validated_range(
                self.compare_date_from, self.compare_date_to, "Periode B:"
            )
            headers, data_rows, totals = self._build_period_comparison(
                date_from, date_to, compare_from, compare_to
            )
            period_title = (
                f"A: {date_from} t/m {date_to}  vs  B: {compare_from} t/m {compare_to}"
            )

        elif report_type == "Overzicht per maand/jaar":
            headers, data_rows, totals = self._build_period_columns(date_from, date_to)

        elif report_type == "Voorraad":
            rows = self.db.get_stock_report()

            headers = ["Artikel", "Categorie", "Voorraad", "Verkoopprijs"]

            data_rows = []
            total_stock = 0

            for row in rows:
                stock = int(row["stock"])
                total_stock += stock

                data_rows.append(
                    [
                        str(row["name"]),
                        str(row["category"]),
                        str(stock),
                        f"€ {float(row['price']):.2f}",
                    ]
                )

            totals = (
                f"Aantal artikelen: {len(rows)}\n"
                f"Totale voorraad: {total_stock}"
            )
        else:
            raise ValueError("Onbekend rapporttype.")

        if report_type == "Voorraad":
            title = "Voorraad"
        elif report_type in COMPARE_TYPES:
            title = f"{report_type} ({self.group_by.lower()}) - {period_title}"
        else:
            title = f"{report_type} - {period_title}"

        return title, headers, data_rows, report_type, totals

    def _build_monthly_overview(
        self, date_from: str, date_to: str
    ) -> tuple[list[str], list[list[str]], str]:
        months = self.db.get_monthly_overview(date_from, date_to)
        headers = [
            "Maand", "Bonnen", "Omzet", "Pin", "Contant", "Inkoop",
            "Brutowinst", "Fooi", "Pinkosten", "Nettowinst", "Marge %",
        ]
        rows: list[list[str]] = []
        sums = {
            key: 0.0
            for key in (
                "receipts", "revenue", "pin_revenue", "cash_revenue", "other_revenue",
                "cost_total", "profit", "tip", "pin_fee", "pin_count", "cash_count",
            )
        }
        for month in months:
            for key in sums:
                sums[key] += month[key]
            net = month["profit"] + month["tip"] - month["pin_fee"]
            margin = net / month["revenue"] * 100 if month["revenue"] > 0 else 0.0
            rows.append(
                [
                    month["month"],
                    str(month["receipts"]),
                    _euro(month["revenue"]),
                    _euro(month["pin_revenue"]),
                    _euro(month["cash_revenue"]),
                    _euro(month["cost_total"]),
                    _euro(month["profit"]),
                    _euro(month["tip"]),
                    _euro(month["pin_fee"]),
                    _euro(net),
                    f"{margin:.1f}%",
                ]
            )

        costs = self.db.get_period_costs(date_from, date_to)
        deposit_not_returned = costs["deposit_paid"] - costs["deposit_returned"]
        net_total = sums["profit"] + sums["tip"] - sums["pin_fee"] - deposit_not_returned
        pin_and_cash = sums["pin_revenue"] + sums["cash_revenue"]
        pin_share = sums["pin_revenue"] / pin_and_cash * 100 if pin_and_cash > 0 else 0.0

        lines = [
            "=== TOTAAL PERIODE ===",
            f"Bonnen: {int(sums['receipts'])}",
            f"Omzet: € {sums['revenue']:.2f}",
            f"Pin: € {sums['pin_revenue']:.2f} ({int(sums['pin_count'])} bonnen, {pin_share:.1f}%)",
            f"Contant: € {sums['cash_revenue']:.2f} ({int(sums['cash_count'])} bonnen)",
        ]
        if sums["other_revenue"] > 0.005:
            lines.append(f"Overig (o.a. historische import): € {sums['other_revenue']:.2f}")
        lines += [
            f"Brutowinst artikelen: € {sums['profit']:.2f}",
            f"Fooi: € {sums['tip']:.2f}",
            f"Pinkosten: € {sums['pin_fee']:.2f}",
            f"Statiegeld niet terug: € {deposit_not_returned:.2f}",
            f"Nettowinst: € {net_total:.2f}",
        ]
        return headers, rows, "\n".join(lines)

    @staticmethod
    def _metric_value(row: Any, metric: str) -> float:
        if metric == "Aantal":
            return float(row["quantity"])
        if metric == "Winst":
            return float(row["profit"])
        return float(row["revenue"])

    @staticmethod
    def _format_metric(value: float, metric: str) -> str:
        if metric == "Aantal":
            return str(int(round(value)))
        return _euro(value)

    def _build_period_comparison(
        self, a_from: str, a_to: str, b_from: str, b_to: str
    ) -> tuple[list[str], list[list[str]], str]:
        group_by = self.group_by
        rows_a = self.db.get_sales_grouped(a_from, a_to, group_by=group_by)
        rows_b = self.db.get_sales_grouped(b_from, b_to, group_by=group_by)

        data: dict[str, dict[str, float]] = {}
        for key, rows in (("a", rows_a), ("b", rows_b)):
            for row in rows:
                entry = data.setdefault(
                    str(row["label"]),
                    {"qa": 0, "qb": 0, "ra": 0.0, "rb": 0.0, "pa": 0.0, "pb": 0.0},
                )
                entry[f"q{key}"] += int(row["quantity"])
                entry[f"r{key}"] += float(row["revenue"])
                entry[f"p{key}"] += float(row["profit"])

        headers = [group_by, "Aantal A", "Aantal B", "Omzet A", "Omzet B", "Verschil", "Verschil %"]
        ordered = sorted(data.items(), key=lambda item: -(item[1]["ra"] + item[1]["rb"]))
        rows_out = [
            [
                label,
                str(int(values["qa"])),
                str(int(values["qb"])),
                _euro(values["ra"]),
                _euro(values["rb"]),
                f"€ {values['rb'] - values['ra']:+.2f}",
                _pct_change(values["ra"], values["rb"]),
            ]
            for label, values in ordered
        ]

        tot = {key: sum(v[key] for v in data.values()) for key in ("qa", "qb", "ra", "rb", "pa", "pb")}
        totals = (
            f"=== PERIODE A ===\n"
            f"Periode: {a_from} t/m {a_to}\n"
            f"Aantal: {int(tot['qa'])}\n"
            f"Omzet: € {tot['ra']:.2f}\n"
            f"Brutowinst: € {tot['pa']:.2f}\n\n"
            f"=== PERIODE B ===\n"
            f"Periode: {b_from} t/m {b_to}\n"
            f"Aantal: {int(tot['qb'])}\n"
            f"Omzet: € {tot['rb']:.2f}\n"
            f"Brutowinst: € {tot['pb']:.2f}\n\n"
            f"=== VERSCHIL (B - A) ===\n"
            f"Omzet: € {tot['rb'] - tot['ra']:+.2f} ({_pct_change(tot['ra'], tot['rb'])})\n"
            f"Brutowinst: € {tot['pb'] - tot['pa']:+.2f} ({_pct_change(tot['pa'], tot['pb'])})"
        )
        return headers, rows_out, totals

    def _build_period_columns(
        self, date_from: str, date_to: str
    ) -> tuple[list[str], list[list[str]], str]:
        group_by = self.group_by
        metric = self.metric
        interval = self.interval
        rows = self.db.get_sales_grouped(date_from, date_to, group_by=group_by, interval=interval)

        periods = sorted({str(row["period_key"]) for row in rows})
        table: dict[str, dict[str, float]] = {}
        for row in rows:
            table.setdefault(str(row["label"]), {})[str(row["period_key"])] = self._metric_value(row, metric)

        ordered = sorted(table.items(), key=lambda item: -sum(item[1].values()))
        headers = [group_by, *periods, "Totaal"]
        rows_out: list[list[str]] = []
        for label, values in ordered:
            rows_out.append(
                [label]
                + [self._format_metric(values.get(period, 0.0), metric) for period in periods]
                + [self._format_metric(sum(values.values()), metric)]
            )

        if group_by != "Totaal" and rows_out:
            column_totals = [sum(values.get(period, 0.0) for values in table.values()) for period in periods]
            rows_out.append(
                ["TOTAAL"]
                + [self._format_metric(value, metric) for value in column_totals]
                + [self._format_metric(sum(column_totals), metric)]
            )

        totals = (
            f"Waarde: {metric}\n"
            f"Indeling: {group_by} per {interval.lower()}\n"
            f"Aantal {interval.lower()}en: {len(periods)}"
        )
        return headers, rows_out, totals

    def _build_monthly_margin_rows(
        self,
        date_from: str,
        date_to: str,
    ) -> list[list[str]]:
        monthly_rows = self.get_margin_report_monthly(
            date_from,
            date_to,
        )

        months: dict[str, list[Any]] = {}

        for row in monthly_rows:
            if is_tip_name(str(row["product_name"])):
                continue
            month = str(row["sale_month"])
            months.setdefault(month, []).append(row)

        overview_by_month = {
            item["month"]: item for item in self.db.get_monthly_overview(date_from, date_to)
        }
        result: list[list[str]] = []

        for month, rows in months.items():
            result.append(
                [
                    f"=== {month} ===",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )

            for row in rows:
                quantity = int(row["quantity_sold"])
                revenue = float(row["revenue"])
                profit = float(row["profit"])

                # Inkoop wordt berekend uit omzet - winst
                cost = revenue - profit

                margin = (
                    profit / revenue * 100
                    if revenue > 0
                    else 0
                )

                result.append(
                    [
                        str(row["product_name"]),
                        str(quantity),
                        f"€ {revenue:.2f}",
                        f"€ {cost:.2f}",
                        f"€ {profit:.2f}",
                        f"{margin:.1f}%",
                    ]
                )

            overview = overview_by_month.get(month)
            if overview is not None:
                net = overview["profit"] + overview["tip"] - overview["pin_fee"]
                result.extend(
                    [
                        [f"Totaal {month}", "", _euro(overview["revenue"]), _euro(overview["cost_total"]), _euro(overview["profit"]), ""],
                        ["  Fooi", "", _euro(overview["tip"]), "", f"+ {_euro(overview['tip'])}", ""],
                        [f"  Pin ({overview['pin_count']} bonnen)", "", _euro(overview["pin_revenue"]), "", "", ""],
                        [f"  Contant ({overview['cash_count']} bonnen)", "", _euro(overview["cash_revenue"]), "", "", ""],
                        ["  Pinkosten", "", "", "", f"- {_euro(overview['pin_fee'])}", ""],
                        ["  Nettowinst", "", "", "", _euro(net), ""],
                    ]
                )

            top_three = sorted(
                rows,
                key=lambda item: int(item["quantity_sold"]),
                reverse=True,
            )[:3]

            result.append(
                [
                    "TOP 3 VERKOCHT",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )

            for index, row in enumerate(top_three, start=1):
                result.append(
                    [
                        f"{index}. {row['product_name']}",
                        f"{int(row['quantity_sold'])} stuks",
                        "",
                        "",
                        "",
                        "",
                    ]
                )

            result.append(
                [
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )

        return result

    def generate_report(self) -> None:
        if self.pin_fee_text.strip() and self.pin_fee_text.strip() != f"{self.db.get_pin_fee_pct():g}":
            self.save_pin_fee_pct(self.pin_fee_text)
        try:
            title, headers, rows, _report_type, totals = self._get_report_payload()
        except ValueError as exc:
            self.status_text = str(exc)
            self.report_title_text = ""
            self.report_totals_text = ""
            self.ids.report_table.clear_widgets()
            return

        self.report_title_text = title
        self.report_totals_text = totals

        if not rows:
            self.ids.report_table.clear_widgets()
            self.status_text = "Geen gegevens voor dit rapport."
            return

        self._render_table(headers, rows)
        self.status_text = "Rapport gegenereerd."

    def export_csv(self) -> None:
        try:
            title, headers, rows, report_type, _totals = self._get_report_payload()
        except ValueError as exc:
            self.status_text = str(exc)
            return

        path: Path
        if sys.platform.startswith("win"):
            try:
                selected_path = self._pick_windows_report_export_file(".csv", report_type)
            except Exception as exc:
                self.status_text = f"Bestandskiezer openen mislukt: {exc}"
                return

            if selected_path is None:
                self.status_text = "Export geannuleerd."
                return

            path = selected_path
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            EXPORT_DIR.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_report_type = str(report_type).lower().replace("/", "-").replace(" ", "_")
            filename = f"{safe_report_type}_{timestamp}.csv"
            path = EXPORT_DIR / filename

        with path.open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([title])
            writer.writerow(headers)
            writer.writerows(rows)
            if _totals.strip():
                writer.writerow([])
                for line in _totals.split("\n"):
                    if line.strip():
                        writer.writerow([part.strip() for part in line.split(":", 1)])

        self.status_text = f"CSV opgeslagen: {path.name}"

    def export_pdf(self) -> None:
        if not REPORTLAB_AVAILABLE:
            self.status_text = "PDF export is niet beschikbaar op dit apparaat."
            return

        try:
            title, headers, rows, report_type, totals = self._get_report_payload()
        except ValueError as exc:
            self.status_text = str(exc)
            return

        path: Path
        if sys.platform.startswith("win"):
            try:
                selected_path = self._pick_windows_report_export_file(".pdf", report_type)
            except Exception as exc:
                self.status_text = f"Bestandskiezer openen mislukt: {exc}"
                return

            if selected_path is None:
                self.status_text = "Export geannuleerd."
                return

            path = selected_path
            path.parent.mkdir(parents=True, exist_ok=True)
        else:
            REPORT_DIR.mkdir(parents=True, exist_ok=True)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            safe_report_type = str(report_type).lower().replace("/", "-").replace(" ", "_")
            filename = f"{safe_report_type}_{timestamp}.pdf"
            path = REPORT_DIR / filename

        styles = getSampleStyleSheet()
        page_size = landscape(A4) if len(headers) >= 8 else A4
        doc = SimpleDocTemplate(
            str(path),
            pagesize=page_size,
            leftMargin=14 * mm,
            rightMargin=14 * mm,
            topMargin=24 * mm,
            bottomMargin=18 * mm,
        )

        elements = []

        if self.report_type == "Voorraad":
            period_text = "Periode: actuele voorraad"
        elif self.report_type == "Vergelijking perioden":
            period_text = (
                f"Periode A: {self.report_date_from.strip()} t/m {self.report_date_to.strip()}  |  "
                f"Periode B: {self.compare_date_from.strip()} t/m {self.compare_date_to.strip()}"
            )
        else:
            period_text = f"Periode: {self.report_date_from.strip()} t/m {self.report_date_to.strip()}"

        exported_text = f"Gegenereerd op: {datetime.now().strftime('%Y-%m-%d %H:%M')}"

        small_style = styles["Normal"].clone("small_style")
        small_style.fontSize = 9
        small_style.leading = 11

        title_style = styles["Title"].clone("report_title")
        title_style.fontName = "Helvetica-Bold"
        title_style.fontSize = 22
        title_style.leading = 24
        title_style.alignment = 1      # gecentreerd

        subtitle_style = styles["Heading2"].clone("subtitle")
        subtitle_style.fontName = "Helvetica-Bold"
        subtitle_style.fontSize = 15
        subtitle_style.leading = 18
        subtitle_style.alignment = 1

        info_style = styles["Normal"].clone("info")
        info_style.fontSize = 10
        info_style.leading = 12
        info_style.alignment = 1

        elements.append(Paragraph("SPEELAKKER KASSA", title_style))
        elements.append(Paragraph("Rapportage", subtitle_style))
        elements.append(Spacer(1, 2 * mm))
        elements.append(Paragraph(report_type.upper(), subtitle_style))
        elements.append(Spacer(1, 2 * mm))
        elements.append(Paragraph(period_text, info_style))
        elements.append(Paragraph(exported_text, info_style))
        elements.append(Spacer(1, 8 * mm))
        data = [headers]
        if rows:
            data.extend(rows)
        else:
            data.append(["Geen gegevens"] + [""] * (len(headers) - 1))

        usable_width = page_size[0] - (14 * mm) - (14 * mm)

        if len(headers) == 3:
            col_widths = [usable_width * 0.50, usable_width * 0.15, usable_width * 0.35]

        elif len(headers) == 4:
            if report_type == "Voorraad":
                col_widths = [
                    usable_width * 0.45,
                    usable_width * 0.25,
                    usable_width * 0.15,
                    usable_width * 0.15,
                ]
            else:
                col_widths = [
                    usable_width * 0.46,
                    usable_width * 0.14,
                    usable_width * 0.20,
                    usable_width * 0.20,
                ]

        elif len(headers) == 6:
            col_widths = [
                usable_width * 0.28,
                usable_width * 0.10,
                usable_width * 0.16,
                usable_width * 0.16,
                usable_width * 0.16,
                usable_width * 0.14,
            ]

        else:
            first_share = 0.10 if headers and headers[0] == "Maand" else 0.24
            other_share = (1 - first_share) / max(len(headers) - 1, 1)
            col_widths = [usable_width * first_share] + [
                usable_width * other_share for _ in headers[1:]
            ]

        table = Table(data, colWidths=col_widths, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E2F3")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
                    ("TOPPADDING", (0, 0), (-1, 0), 8),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.whitesmoke, colors.lightgrey]),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ]
            )
        )

        elements.append(table)
        elements.append(Spacer(1, 8 * mm))

        summary_data = []

        for line in totals.split("\n"):
            if not line.strip():
                continue

            if line.startswith("==="):
                summary_data.append(
                    [Paragraph(f"<b>{line.replace('=', '').strip()}</b>", styles["Normal"]), ""]
                )
                continue

            if ":" in line:
                left, right = line.split(":", 1)
                summary_data.append([left.strip(), right.strip()])
            else:
                summary_data.append([line.strip(), ""])

        summary_table = Table(
            summary_data,
            colWidths=[75 * mm, 70 * mm],
        )

        summary_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E2F3")),
                    ("SPAN", (0, 0), (1, 0)),

                    ("GRID", (0, 0), (-1, -1), 0.3, colors.lightgrey),

                    ("BACKGROUND", (0, 0), (-1, -1), colors.whitesmoke),

                    ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),

                    ("ALIGN", (1, 0), (1, -1), "RIGHT"),

                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )

        from reportlab.platypus import KeepTogether

        summary_block = [
            Paragraph("<b>Samenvatting</b>", styles["Heading2"]),
            Spacer(1, 3 * mm),
            summary_table,
        ]

        elements.append(KeepTogether(summary_block))

        def draw_header(pdf_canvas, pdf_doc):
            pdf_canvas.saveState()
            pdf_canvas.setFont("Helvetica", 9)
            page_width, page_height = pdf_doc.pagesize
            pdf_canvas.drawString(
                pdf_doc.leftMargin,
                page_height - 10 * mm,
                "Speelakker Kassa",
            )

            if LOGO_FILE.exists():
                try:
                    img = ImageReader(str(LOGO_FILE))
                    logo_w = 28 * mm
                    logo_h = 14 * mm
                    x = page_width - pdf_doc.rightMargin - logo_w
                    y = page_height - 16 * mm
                    pdf_canvas.drawImage(
                        img,
                        x,
                        y,
                        width=logo_w,
                        height=logo_h,
                        preserveAspectRatio=True,
                        mask="auto",
                    )
                except Exception:
                    pass

            page_number = pdf_canvas.getPageNumber()
            pdf_canvas.setFont("Helvetica", 9)

            pdf_canvas.drawRightString(
                page_width - pdf_doc.rightMargin - 2 * mm,
                10 * mm,
                f"Pagina {page_number}"
            )

            pdf_canvas.restoreState()

        doc.build(elements, onFirstPage=draw_header, onLaterPages=draw_header)
        self.status_text = f"PDF opgeslagen: {path.name}"
