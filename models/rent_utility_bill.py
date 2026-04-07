# -*- coding: utf-8 -*-
from odoo import models, fields, api


class RentUtilityBill(models.Model):
    _name = "rent.utility.bill"
    _description = "Utility Bill"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "bill_type, property_id, unit_id"

    name = fields.Char(
        string="Bill ID",
        required=True,
        copy=False,
        readonly=True,
        default="New",
        tracking=True,
    )

    bill_type = fields.Selection(
        [
            ("electricity", "Electricity Bill"),
            ("gas", "Gas Bill"),
            ("water", "Water Bill"),
            ("guard", "Guard Bill"),
        ],
        string="Bill Type",
        required=True,
        tracking=True,
        index=True,
    )

    property_id = fields.Many2one(
        "rent.property",
        string="Building",
        required=True,
        ondelete="cascade",
    )

    unit_id = fields.Many2one(
        "rent.unit",
        string="Unit",
        required=True,
        ondelete="cascade",
    )

    meter_no = fields.Char(
        string="Meter No",
        compute="_compute_meter_no",
        store=True,
        readonly=True,
    )

    bill_code = fields.Char(string="Provider Bill Code")
    bill_date = fields.Date(string="Bill Date", default=fields.Date.context_today)
    due_date = fields.Date(string="Due Date")
    bill_month = fields.Char(string="Bill Month")
    amount = fields.Float(string="Amount", default=0.0)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("due", "Due"),
            ("paid", "Paid"),
            ("cancel", "Cancelled"),
        ],
        string="State",
        default="draft",
        tracking=True,
    )

    note = fields.Text()

    _sql_constraints = [
        ("uniq_unit_bill_type", "unique(unit_id, bill_type)", "Only one utility row per unit and bill type is allowed."),
    ]

    @api.depends(
        "bill_type",
        "unit_id",
        "unit_id.fixed_gas_meter_no",
        "unit_id.fixed_electric_meter_no",
        "unit_id.fixed_water_meter_no",
    )
    def _compute_meter_no(self):
        for rec in self:
            meter = False
            if rec.unit_id:
                if rec.bill_type == "gas":
                    meter = rec.unit_id.fixed_gas_meter_no
                elif rec.bill_type == "electricity":
                    meter = rec.unit_id.fixed_electric_meter_no
                elif rec.bill_type == "water":
                    meter = rec.unit_id.fixed_water_meter_no
                elif rec.bill_type == "guard":
                    meter = False
            rec.meter_no = meter or False

    @api.model_create_multi
    def create(self, vals_list):
        seq = self.env["ir.sequence"]
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = seq.next_by_code("rent.utility.bill") or "UBILL/00001"
        return super().create(vals_list)