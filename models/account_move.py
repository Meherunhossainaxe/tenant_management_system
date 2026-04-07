# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError
from datetime import date
from calendar import monthrange


class AccountMove(models.Model):
    _inherit = "account.move"

    # -------------------------
    # Custom links/fields
    # -------------------------
    unit_id = fields.Many2one("rent.unit", string="Unit")
    occupancy_id = fields.Many2one("rent.occupancy", string="Occupancy", index=True)
    rent_payment_id = fields.Many2one("rent.payment", string="Payment Method", index=True)

    rent_paid_icon = fields.Boolean(
        string="Paid",
        compute="_compute_rent_paid_icon",
        store=False,
    )

    @api.depends("payment_state")
    def _compute_rent_paid_icon(self):
        for m in self:
            m.rent_paid_icon = (m.payment_state == "paid")

    # -------------------------
    # Button action (optional)
    # -------------------------
    def action_collect_rent_payment(self):
        self.ensure_one()

        if self.move_type != "out_invoice":
            raise UserError(_("Only customer invoices allowed."))

        if self.payment_state == "paid":
            raise UserError(_("Invoice already paid."))

        today = fields.Date.context_today(self)
        first_day = date(today.year, today.month, 1)
        last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])

        invoices = self.search([
            ("move_type", "=", "out_invoice"),
            ("partner_id", "=", self.partner_id.id),
            ("state", "=", "posted"),
            ("payment_state", "!=", "paid"),
            ("invoice_date", ">=", first_day),
            ("invoice_date", "<=", last_day),
        ])

        if not invoices:
            raise UserError(_("No due bills found for this month."))

        total_due = sum(inv.amount_residual for inv in invoices)

        journal = self.env["account.journal"].search(
            [("type", "in", ["cash", "bank"]), ("company_id", "=", self.env.company.id)],
            limit=1,
        )
        if not journal:
            raise UserError(_("Please configure a Cash/Bank journal."))

        payment = self.env["account.payment"].create({
            "payment_type": "inbound",
            "partner_type": "customer",
            "partner_id": self.partner_id.id,
            "amount": total_due,
            "currency_id": self.currency_id.id,
            "date": today,
            "journal_id": journal.id,
            "ref": _("Rent Payment - %s") % (today.strftime("%B %Y")),
        })
        payment.action_post()

        pay_lines = payment.line_ids.filtered(
            lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
        )
        inv_lines = invoices.line_ids.filtered(
            lambda l: l.account_id.account_type == "asset_receivable" and not l.reconciled
        )
        (pay_lines + inv_lines).reconcile()

        self.message_post(body=_("Payment Successful. Total Paid: %s") % total_due)

        # If you have a receipt report, you can return it; otherwise reload
        # return self.env.ref("tenant_management_system.action_report_rent_payment_receipt").report_action(payment)
        return {"type": "ir.actions.client", "tag": "reload"}