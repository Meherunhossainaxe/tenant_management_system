# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError
from datetime import date


class RentOccupancy(models.Model):
    _name = "rent.occupancy"
    _description = "Occupancy (No Lease)"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(string="Name", default="New", readonly=True, copy=False, required=True)

    tenant_id = fields.Many2one(
        "res.partner",
        string="Tenant",
        required=True,
        domain=[("is_tenant", "=", True)],
    )

    unit_id = fields.Many2one(
        "rent.unit",
        string="Apartment Unit",
        required=True,
        ondelete="cascade",
    )

    start_date = fields.Date(required=True, default=fields.Date.today)
    end_date = fields.Date()

    rent_amount = fields.Monetary(required=True)

    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    billing_day = fields.Integer(default=1)

    state = fields.Selection(
        [("active", "Active"), ("inactive", "Inactive")],
        default="active",
        tracking=True,
        required=True,
    )

    vehicle_owner_name = fields.Char()
    vehicle_number_plate = fields.Char()
    vehicle_type = fields.Selection(
        [("car", "Car"), ("bike", "Bike"), ("other", "Other")]
    )
    vehicle_brand_model = fields.Char()

    _sql_constraints = [
        ("occupancy_name_uniq", "unique(name)", "Occupancy number must be unique!")
    ]

    # -------------------------------------------------------
    # CREATE
    # -------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):

        for vals in vals_list:
            if vals.get("name", "New") == "New":
                seq = self.env["ir.sequence"].next_by_code("rent.occupancy")
                if not seq:
                    raise ValidationError(
                        _("Create an ir.sequence with code 'rent.occupancy'")
                    )
                vals["name"] = seq

        recs = super().create(vals_list)

        recs._sync_units_status()

        return recs

    # -------------------------------------------------------
    # WRITE
    # -------------------------------------------------------
    def write(self, vals):

        old_units = {o.id: o.unit_id.id for o in self}

        res = super().write(vals)

        for occ in self:

            if "unit_id" in vals or "state" in vals or "tenant_id" in vals:
                occ._sync_units_status()

                old_unit_id = old_units.get(occ.id)

                if old_unit_id and old_unit_id != occ.unit_id.id:

                    unit = self.env["rent.unit"].browse(old_unit_id)

                    still_active = self.search_count([
                        ("state", "=", "active"),
                        ("id", "!=", occ.id),
                        ("unit_id", "=", unit.id),
                    ])

                    if not still_active:
                        unit.status = "available"
                        occ._clear_unit_renter(unit)

        return res

    # -------------------------------------------------------
    # BUTTON
    # -------------------------------------------------------
    def action_end(self):

        for occ in self:
            if occ.state != "active":
                continue

            occ.write({
                "state": "inactive",
                "end_date": fields.Date.context_today(self),
            })

        return True

    # -------------------------------------------------------
    # SET RENTER
    # -------------------------------------------------------
    def _set_unit_renter(self, unit):

        vals = {}

        if "renter_id" in unit._fields:
            vals["renter_id"] = self.tenant_id.id

        if "renter_phone" in unit._fields:
            vals["renter_phone"] = self.tenant_id.phone or self.tenant_id.mobile

        if vals:
            unit.write(vals)

    # -------------------------------------------------------
    # CLEAR RENTER
    # -------------------------------------------------------
    def _clear_unit_renter(self, unit):

        vals = {}

        if "renter_id" in unit._fields:
            vals["renter_id"] = False

        if "renter_phone" in unit._fields:
            vals["renter_phone"] = False

        if vals:
            unit.write(vals)

    # -------------------------------------------------------
    # VALIDATION + UNIT STATUS
    # -------------------------------------------------------
    def _sync_units_status(self):

        for occ in self:

            # Tenant cannot have 2 active occupancies
            if occ.state == "active":

                dup = self.search_count([
                    ("id", "!=", occ.id),
                    ("tenant_id", "=", occ.tenant_id.id),
                    ("state", "=", "active"),
                ])

                if dup:
                    raise ValidationError(
                        _("This tenant already has an ACTIVE occupancy.")
                    )

                # Prevent double booking of apartment
                other = self.search([
                    ("state", "=", "active"),
                    ("id", "!=", occ.id),
                    ("unit_id", "=", occ.unit_id.id),
                ], limit=1)

                if other:
                    raise ValidationError(
                        _("Apartment %s already has an active tenant.") % occ.unit_id.name
                    )

                occ.unit_id.status = "occupied"
                occ._set_unit_renter(occ.unit_id)

            else:

                remaining = self.search_count([
                    ("state", "=", "active"),
                    ("id", "!=", occ.id),
                    ("unit_id", "=", occ.unit_id.id),
                ])

                if not remaining:
                    occ.unit_id.status = "available"
                    occ._clear_unit_renter(occ.unit_id)

    # -------------------------------------------------------
    # CRON RENT INVOICE
    # -------------------------------------------------------
    def _cron_generate_rent_invoices(self):

        today = date.today()

        occs = self.search([("state", "=", "active")])

        income_account = self.env["account.account"].search([
            ("account_type", "=", "income"),
            ("company_id", "=", self.env.company.id),
        ], limit=1)

        if not income_account:
            return

        for occ in occs:

            if occ.billing_day != today.day:
                continue

            existing = self.env["account.move"].search([
                ("occupancy_id", "=", occ.id),
                ("move_type", "=", "out_invoice"),
                ("state", "in", ["draft", "posted"]),
                ("invoice_date", ">=", date(today.year, today.month, 1)),
            ], limit=1)

            if existing:
                continue

            month_key = f"{today.year}-{today.month:02d}"

            inv = self.env["account.move"].create({
                "move_type": "out_invoice",
                "partner_id": occ.tenant_id.id,
                "invoice_date": today,
                "unit_id": occ.unit_id.id,
                "occupancy_id": occ.id,
                "invoice_line_ids": [(0, 0, {
                    "name": f"Rent {month_key} - {occ.unit_id.name}",
                    "quantity": 1,
                    "price_unit": occ.rent_amount,
                    "account_id": income_account.id,
                })]
            })

            inv.action_post()