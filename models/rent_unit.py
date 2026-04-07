# -*- coding: utf-8 -*-
from odoo import models, fields, api


class RentUnit(models.Model):
    _name = "rent.unit"
    _description = "Unit (Apartment/Garage)"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "property_id, floor_no, sequence, name"

    property_id = fields.Many2one(
        "rent.property",
        string="Building",
        required=True,
        ondelete="cascade",
    )

    name = fields.Char(required=True, tracking=True)
    code = fields.Char()

    floor_no = fields.Integer(string="Floor No", default=1, required=True)
    sequence = fields.Integer(string="Sequence", default=10)

    unit_type = fields.Selection(
        [("apartment", "Apartment")],
        default="apartment",
        required=True,
        tracking=True,
    )

    status = fields.Selection(
        [("available", "Available"), ("occupied", "Occupied"), ("maintenance", "Maintenance")],
        default="available",
        tracking=True,
    )

    rent_amount = fields.Monetary(string="Rent Amount")
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    fixed_gas_meter_no = fields.Char(string="Gas Meter No")
    fixed_electric_meter_no = fields.Char(string="Electric Meter No")
    fixed_water_meter_no = fields.Char(string="Water Meter No")

    garage_slot_no = fields.Char(string="Garage Slot No")
    garage_size = fields.Selection(
        [("small", "Small"), ("medium", "Medium"), ("large", "Large")],
        string="Garage Size",
    )

    bedroom_count = fields.Integer(string="Bedrooms", default=0)
    kitchen_count = fields.Integer(string="Kitchens", default=0)
    washroom_count = fields.Integer(string="Washrooms", default=0)
    balcony_count = fields.Integer(string="Balconies", default=0)
    has_living_room = fields.Integer(string="Living Room", default=0)
    has_dining_room = fields.Integer(string="Dining Room", default=0)
    layout_note = fields.Char(string="Layout Note")

    occupancy_ids = fields.One2many("rent.occupancy", "unit_id", string="Occupancies")

    active_occupancy_id = fields.Many2one(
        "rent.occupancy",
        string="Active Occupancy",
        compute="_compute_active_occupancy",
        store=True,
        readonly=True,
    )

    renter_id = fields.Many2one(
        "res.partner",
        string="Renter",
        compute="_compute_renter",
        store=True,
        readonly=True,
        tracking=True,
    )
    renter_phone = fields.Char(string="Renter Phone", compute="_compute_renter", store=True, readonly=True)
    renter_email = fields.Char(string="Renter Email", compute="_compute_renter", store=True, readonly=True)
    renter_nid_passport = fields.Char(string="Renter NID/Passport", compute="_compute_renter", store=True, readonly=True)

    utility_bill_ids = fields.One2many("rent.utility.bill", "unit_id", string="Utility Bills")

    _sql_constraints = [
        ("unit_name_property_uniq", "unique(property_id, name)", "Unit name must be unique per building."),
    ]

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        recs._sync_utility_bill_directory()
        return recs

    def write(self, vals):
        res = super().write(vals)

        if any(
            key in vals
            for key in [
                "fixed_gas_meter_no",
                "fixed_electric_meter_no",
                "fixed_water_meter_no",
                "property_id",
            ]
        ):
            self._sync_utility_bill_directory()

        return res

    @api.depends("occupancy_ids.state", "occupancy_ids.start_date")
    def _compute_active_occupancy(self):
        for unit in self:
            active = unit.occupancy_ids.filtered(lambda o: o.state == "active")
            active = active.sorted(lambda o: o.start_date or fields.Date.today(), reverse=True)
            unit.active_occupancy_id = active[:1].id if active else False

    @api.depends(
        "active_occupancy_id",
        "active_occupancy_id.tenant_id",
        "active_occupancy_id.tenant_id.phone",
        "active_occupancy_id.tenant_id.email",
    )
    def _compute_renter(self):
        for unit in self:
            tenant = unit.active_occupancy_id.tenant_id if unit.active_occupancy_id else False
            unit.renter_id = tenant.id if tenant else False
            unit.renter_phone = tenant.phone if tenant else False
            unit.renter_email = tenant.email if tenant else False
            unit.renter_nid_passport = getattr(tenant, "nid_passport", False) if tenant else False

    def _sync_utility_bill_directory(self):
        UtilityBill = self.env["rent.utility.bill"].sudo()

        for unit in self:
            if not unit.property_id:
                continue

            utility_map = {
                "gas": unit.fixed_gas_meter_no,
                "electricity": unit.fixed_electric_meter_no,
                "water": unit.fixed_water_meter_no,
            }

            for bill_type, meter in utility_map.items():
                rows = UtilityBill.search([
                    ("unit_id", "=", unit.id),
                    ("bill_type", "=", bill_type),
                ])

                if not meter:
                    if rows:
                        rows.unlink()
                    continue

                vals = {
                    "property_id": unit.property_id.id,
                    "unit_id": unit.id,
                    "bill_type": bill_type,
                }

                if rows:
                    first_row = rows[0]
                    first_row.write(vals)

                    if len(rows) > 1:
                        extra_rows = rows - first_row
                        extra_rows.unlink()
                else:
                    UtilityBill.create(vals)