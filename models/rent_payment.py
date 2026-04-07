# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import date
from calendar import monthrange


class RentPayment(models.Model):
    _name = "rent.payment"
    _description = "Payment Information"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "id desc"

    name = fields.Char(default="New", readonly=True, copy=False)

    tenant_id = fields.Many2one(
        "res.partner",
        string="Tenant",
        required=True,
        domain=[("is_tenant", "=", True)],
        tracking=True,
    )

    occupancy_id = fields.Many2one(
        "rent.occupancy",
        string="Occupancy",
        required=True,
        tracking=True,
    )

    unit_id = fields.Many2one(
        related="occupancy_id.unit_id",
        string="Apartment Unit",
        store=True,
        readonly=True,
    )

    currency_id = fields.Many2one(
        "res.currency",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    period_date = fields.Date(
        string="Billing Month",
        default=fields.Date.context_today,
        required=True,
        tracking=True,
    )

    # Invoice
    invoice_id = fields.Many2one("account.move", string="Invoice", readonly=True, copy=False)

    invoice_payment_state = fields.Selection(
        related="invoice_id.payment_state",
        string="Payment Status",
        readonly=True,
        store=False,
    )

    # Totals
    amount_total = fields.Monetary(
        string="Total",
        currency_field="currency_id",
        compute="_compute_amounts",
        store=True,
    )

    amount_due = fields.Monetary(
        string="Due",
        currency_field="currency_id",
        compute="_compute_amounts",
        store=True,
    )

    # Editable bill amounts
    gas_amount = fields.Monetary(string="Gas", currency_field="currency_id", default=0.0)
    electric_amount = fields.Monetary(string="Electricity", currency_field="currency_id", default=0.0)
    water_amount = fields.Monetary(string="Water", currency_field="currency_id", default=0.0)
    guard_amount = fields.Monetary(string="Guard", currency_field="currency_id", default=0.0)
    other_amount = fields.Monetary(string="Other", currency_field="currency_id", default=0.0)

    line_ids = fields.One2many("rent.payment.line", "payment_id", string="Bills", copy=False)

    state = fields.Selection(
        [("draft", "Draft"), ("invoiced", "Invoiced"), ("paid", "Paid")],
        default="draft",
        tracking=True,
        required=True,
    )

    # -------------------------
    # Sequence
    # -------------------------
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("rent.payment") or "PAY/00001"
        return super().create(vals_list)

    # -------------------------
    # Date helpers
    # -------------------------
    def _get_month_range(self):
        self.ensure_one()
        d = self.period_date or fields.Date.context_today(self)
        d = fields.Date.to_date(d)
        first_day = date(d.year, d.month, 1)
        last_day = date(d.year, d.month, monthrange(d.year, d.month)[1])
        return first_day, last_day

    def _get_month_label(self):
        self.ensure_one()
        d = self.period_date or fields.Date.context_today(self)
        d = fields.Date.to_date(d)
        return d.strftime("%B %Y")

    # -------------------------
    # Build lines
    # -------------------------
    def _rebuild_lines(self):
        for rec in self:
            rec.line_ids = [(5, 0, 0)]

            if not rec.occupancy_id:
                continue

            month_label = rec._get_month_label()
            unit_name = rec.unit_id.name if rec.unit_id else ""

            lines = []

            # Rent
            rent_amt = rec.occupancy_id.rent_amount or 0.0
            lines.append((0, 0, {
                "name": f"Rent ({month_label}) - {unit_name}",
                "amount": rent_amt,
                "bill_type": "rent",
                "utility_bill_id": False,
            }))

            # Gas
            if rec.gas_amount and rec.gas_amount > 0:
                lines.append((0, 0, {
                    "name": f"Gas ({month_label})",
                    "amount": rec.gas_amount,
                    "bill_type": "gas",
                    "utility_bill_id": False,
                }))

            # Electricity
            if rec.electric_amount and rec.electric_amount > 0:
                lines.append((0, 0, {
                    "name": f"Electricity ({month_label})",
                    "amount": rec.electric_amount,
                    "bill_type": "electricity",
                    "utility_bill_id": False,
                }))

            # Water
            if rec.water_amount and rec.water_amount > 0:
                lines.append((0, 0, {
                    "name": f"Water ({month_label})",
                    "amount": rec.water_amount,
                    "bill_type": "water",
                    "utility_bill_id": False,
                }))

            # Guard
            if rec.guard_amount and rec.guard_amount > 0:
                lines.append((0, 0, {
                    "name": f"Guard ({month_label})",
                    "amount": rec.guard_amount,
                    "bill_type": "guard",
                    "utility_bill_id": False,
                }))

            # Other
            if rec.other_amount and rec.other_amount > 0:
                lines.append((0, 0, {
                    "name": f"Other ({month_label})",
                    "amount": rec.other_amount,
                    "bill_type": "other",
                    "utility_bill_id": False,
                }))

            rec.line_ids = lines

    # -------------------------
    # Onchange
    # -------------------------
    @api.onchange(
        "occupancy_id",
        "period_date",
        "gas_amount",
        "electric_amount",
        "water_amount",
        "guard_amount",
        "other_amount",
    )
    def _onchange_rebuild(self):
        for rec in self:
            if rec.occupancy_id:
                rec._rebuild_lines()

    # -------------------------
    # Compute totals
    # -------------------------
    @api.depends("invoice_id", "invoice_id.amount_total", "invoice_id.amount_residual", "line_ids.amount")
    def _compute_amounts(self):
        for rec in self:
            if rec.invoice_id:
                rec.amount_total = rec.invoice_id.amount_total or 0.0
                rec.amount_due = rec.invoice_id.amount_residual or 0.0
            else:
                total = sum(rec.line_ids.mapped("amount")) if rec.line_ids else 0.0
                rec.amount_total = total
                rec.amount_due = total

    # -------------------------
    # Buttons
    # -------------------------
    def action_refresh_payment_state(self):
        for rec in self:
            rec._rebuild_lines()

            if rec.invoice_id and rec.invoice_id.payment_state == "paid":
                rec.state = "paid"
            elif rec.invoice_id:
                rec.state = "invoiced"
            else:
                rec.state = "draft"

        return {"type": "ir.actions.client", "tag": "reload"}

    def action_create_invoice(self):
        self.ensure_one()

        if not self.tenant_id or not self.occupancy_id:
            raise UserError(_("Please select Tenant and Occupancy first."))

        if self.invoice_id:
            return self.action_open_invoice()

        self._rebuild_lines()

        if not self.line_ids:
            raise UserError(_("No bill lines found."))

        income_account = self.env["account.account"].search([
            ("account_type", "=", "income"),
            ("company_id", "=", self.env.company.id),
        ], limit=1)
        if not income_account:
            raise UserError(_("No Income account found. Configure an income account first."))

        inv_lines = []
        for ln in self.line_ids:
            if (ln.amount or 0.0) <= 0.0:
                continue
            inv_lines.append((0, 0, {
                "name": ln.name,
                "quantity": 1.0,
                "price_unit": ln.amount,
                "account_id": income_account.id,
            }))

        if not inv_lines:
            raise UserError(_("All amounts are 0. Please add rent or bill amounts."))

        inv = self.env["account.move"].create({
            "move_type": "out_invoice",
            "partner_id": self.tenant_id.id,
            "invoice_date": fields.Date.context_today(self),
            "invoice_line_ids": inv_lines,
        })
        inv.action_post()

        self.invoice_id = inv.id
        self.state = "invoiced"

        return self.action_open_invoice()

    def action_open_invoice(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_("No invoice created yet."))
        return {
            "type": "ir.actions.act_window",
            "name": _("Invoice"),
            "res_model": "account.move",
            "view_mode": "form",
            "res_id": self.invoice_id.id,
            "target": "current",
        }

    def action_print_receipt(self):
        self.ensure_one()
        if not self.invoice_id:
            raise UserError(_("No invoice to print."))
        if self.invoice_id.payment_state != "paid":
            raise UserError(_("Invoice is not paid yet."))
        return self.invoice_id.action_print_invoice()


class RentPaymentLine(models.Model):
    _name = "rent.payment.line"
    _description = "Payment Bill Line"
    _order = "id asc"

    payment_id = fields.Many2one("rent.payment", required=True, ondelete="cascade")
    name = fields.Char(required=True)
    amount = fields.Monetary(required=True, default=0.0)

    currency_id = fields.Many2one(
        related="payment_id.currency_id",
        store=True,
        readonly=True,
    )

    bill_type = fields.Selection(
        [
            ("rent", "Rent"),
            ("gas", "Gas"),
            ("electricity", "Electricity"),
            ("water", "Water"),
            ("guard", "Guard"),
            ("other", "Other"),
        ],
        default="other",
        required=True,
    )

    utility_bill_id = fields.Many2one(
        "rent.utility.bill",
        string="Utility Bill",
        ondelete="set null",
    )