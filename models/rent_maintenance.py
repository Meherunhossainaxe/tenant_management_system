# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import ValidationError


class RentMaintenance(models.Model):
    _name = "rent.maintenance"
    _description = "Maintenance Request"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _order = "request_date desc, id desc"

    name = fields.Char(string="Request No", default="New", readonly=True, copy=False)

    request_date = fields.Date(string="Request Date", default=fields.Date.context_today, tracking=True)

    unit_id = fields.Many2one(
        "rent.unit",
        string="Unit",
        required=True,
        ondelete="cascade",
        tracking=True,
    )

    tenant_id = fields.Many2one(
        "res.partner",
        string="Tenant",
        compute="_compute_tenant",
        store=True,
        readonly=True,
    )

    issue_type = fields.Selection(
        [
            ("electric", "Electric Problem"),
            ("water", "Water Problem"),
            ("gas", "Gas Problem"),
            ("tap", "Tap/Faucet Problem"),
            ("other", "Other"),
        ],
        string="Issue Type",
        required=True,
        tracking=True,
    )

    priority = fields.Selection(
        [
            ("low", "Low"),
            ("normal", "Normal"),
            ("high", "High"),
            ("urgent", "Urgent"),
        ],
        default="normal",
        tracking=True,
        required=True,
    )

    description = fields.Text(string="Description")

    state = fields.Selection(
        [
            ("new", "New"),
            ("in_progress", "In Progress"),
            ("done", "Done"),
            ("cancel", "Cancelled"),
        ],
        default="new",
        tracking=True,
        required=True,
    )

    @api.depends("unit_id", "unit_id.active_occupancy_id", "unit_id.active_occupancy_id.tenant_id")
    def _compute_tenant(self):
        for rec in self:
            rec.tenant_id = rec.unit_id.active_occupancy_id.tenant_id.id if rec.unit_id.active_occupancy_id else False

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("rent.maintenance") or "MR/0001"
        return super().create(vals_list)

    # Buttons
    def action_mark_in_progress(self):
        for rec in self:
            rec.state = "in_progress"
        return True

    def action_mark_done(self):
        for rec in self:
            rec.state = "done"
        return True

    def action_cancel(self):
        for rec in self:
            rec.state = "cancel"
        return True
