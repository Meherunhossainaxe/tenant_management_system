# -*- coding: utf-8 -*-
from odoo import models, fields, api
from odoo.exceptions import ValidationError


class RentProperty(models.Model):
    _name = "rent.property"
    _description = "Rent Property / Building"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char(required=True, tracking=True)
    code = fields.Char(required=True, tracking=True)

    floors_count = fields.Integer(string="Floors Count", default=1)
    garages_count = fields.Integer(string="Garages Count", default=0)

    unit_ids = fields.One2many(
        "rent.unit",
        "property_id",
        string="Units",
    )

    units_count = fields.Integer(string="Units", compute="_compute_units_count")

    @api.depends("unit_ids")
    def _compute_units_count(self):
        for rec in self:
            rec.units_count = len(rec.unit_ids)

    def action_open_units(self):
        self.ensure_one()
        action = self.env.ref("tenant_management_system.rent_unit_action").read()[0]
        action["domain"] = [("property_id", "=", self.id)]
        action["context"] = dict(self.env.context, default_property_id=self.id)
        return action

    _sql_constraints = [
        ("code_uniq", "unique(code)", "Building code must be unique!"),
    ]

    @api.constrains("floors_count", "garages_count")
    def _check_counts(self):
        for rec in self:
            if rec.floors_count < 1:
                raise ValidationError("Floors Count must be at least 1.")
            if rec.garages_count < 0:
                raise ValidationError("Garages Count cannot be negative.")
            if rec.floors_count > 26:
                raise ValidationError("Max floors supported is 26 (A to Z).")

    def action_print_units_report(self):
        self.ensure_one()
        return self.env.ref(
            "tenant_management_system.action_report_property_units"
        ).report_action(self)

    # Generate garages only
    def action_generate_garages(self):

        RentUnit = self.env["rent.unit"]

        for rec in self:

            if rec.garages_count <= 0:
                raise ValidationError("Garages Count must be greater than 0.")

            to_create = []

            for i in range(1, rec.garages_count + 1):

                unit_name = f"G{i}"

                exists = RentUnit.search([
                    ("property_id", "=", rec.id),
                    ("unit_type", "=", "garage"),
                    ("name", "=", unit_name),
                ], limit=1)

                if exists:
                    continue

                to_create.append({
                    "name": unit_name,
                    "code": unit_name,
                    "property_id": rec.id,
                    "unit_type": "garage",
                    "floor": "0",
                    "status": "available",
                    "garage_slot_no": unit_name,
                })

            if to_create:
                RentUnit.create(to_create)

        return {"type": "ir.actions.client", "tag": "reload"}