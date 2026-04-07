# -*- coding: utf-8 -*-
from odoo import models, fields, api


class TMSDashboard(models.Model):
    _name = "tms.dashboard"
    _description = "Tenant Management Dashboard"

    name = fields.Char(default="Dashboard", readonly=True)

    vacant_count = fields.Integer(compute="_compute_counts", store=False)
    pending_payment_count = fields.Integer(compute="_compute_counts", store=False)
    pending_maintenance_count = fields.Integer(compute="_compute_counts", store=False)
    total_tenants_count = fields.Integer(compute="_compute_counts", store=False)

    recent_renter_ids = fields.One2many(
        "tms.dashboard.renter",
        "dashboard_id",
        string="Recent Renters",
        compute="_compute_recent_renters",
        store=False,
    )

    @api.depends()
    def _compute_counts(self):
        Unit = self.env["rent.unit"]
        Occ = self.env["rent.occupancy"]

        # ✅ FIX: correct model name
        Pay = self.env["rent.payment"]

        # ✅ SAFE: rent.maintenance might not exist in your module
        Maint = self.env["rent.maintenance"] if "rent.maintenance" in self.env else False

        for rec in self:
            rec.vacant_count = Unit.search_count([
                ("status", "=", "available"),
                ("unit_type", "=", "apartment"),
            ])

            rec.pending_payment_count = Pay.search_count([
                ("state", "=", "pending"),
            ])

            rec.pending_maintenance_count = Maint.search_count([
                ("state", "=", "pending"),
            ]) if Maint else 0

            rec.total_tenants_count = Occ.search_count([
                ("state", "=", "active"),
            ])

    @api.depends()
    def _compute_recent_renters(self):
        Occ = self.env["rent.occupancy"]

        for dashboard in self:
            dashboard.recent_renter_ids = [(5, 0, 0)]

            occs = Occ.search([("state", "=", "active")], order="start_date desc", limit=10)

            lines = []
            for occ in occs:
                lines.append((0, 0, {
                    "tenant_name": occ.tenant_id.name or "",
                    "unit_name": occ.unit_id.name or "",
                    "phone": occ.tenant_id.phone or "",
                }))

            dashboard.recent_renter_ids = lines


class TmsDashboardRenter(models.Model):
    _name = "tms.dashboard.renter"
    _description = "Dashboard Renter Line"
    _order = "id desc"

    dashboard_id = fields.Many2one("tms.dashboard", required=True, ondelete="cascade")
    tenant_name = fields.Char()
    unit_name = fields.Char()
    phone = fields.Char()