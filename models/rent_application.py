# -*- coding: utf-8 -*-
from odoo import models, fields, api, _
from odoo.exceptions import UserError, ValidationError


class RentApplication(models.Model):
    _name = "rent.application"
    _description = "Rent Application"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    # ----------------------------
    # Applicant
    # ----------------------------
    name = fields.Char(string="Applicant Name", required=True, tracking=True)
    phone = fields.Char(string="Phone", tracking=True)
    email = fields.Char(string="Email")
    nid_passport = fields.Char(string="NID/Passport")

    # ----------------------------
    # Building + Unit
    # ----------------------------
    property_id = fields.Many2one(
        "rent.property",
        string="Building",
        required=True,
        tracking=True,
    )

    unit_id = fields.Many2one(
        "rent.unit",
        string="Unit",
        required=True,
        domain="[('property_id', '=', property_id)]",
        tracking=True,
    )

    move_in_date = fields.Date(string="Move In Date")

    # ----------------------------
    # Currency and rent
    # ----------------------------
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
        required=True,
    )

    rent_amount = fields.Monetary(
        string="Rent Amount",
        currency_field="currency_id",
        tracking=True,
    )

    garage_slot_no = fields.Char(string="Garage Slot No", tracking=True)

    gas_meter_no = fields.Char(string="Gas Meter No", tracking=True)
    electric_meter_no = fields.Char(string="Electric Meter No", tracking=True)
    water_meter_no = fields.Char(string="Water Meter No", tracking=True)

    vehicle_number_plate = fields.Char(string="Vehicle Number Plate")
    vehicle_type = fields.Selection(
        [("car", "Car"), ("bike", "Bike"), ("other", "Other")],
        string="Vehicle Type",
    )
    vehicle_brand_model = fields.Char(string="Vehicle Brand/Model")

    note = fields.Text(string="Note")

    # ----------------------------
    # Workflow
    # ----------------------------
    state = fields.Selection(
        [("new", "New"), ("approved", "Approved"), ("rejected", "Rejected")],
        string="State",
        default="new",
        tracking=True,
        required=True,
    )

    occupancy_id = fields.Many2one(
        "rent.occupancy",
        string="Occupancy",
        readonly=True,
        copy=False
    )

    # ----------------------------
    # Onchange
    # ----------------------------
    @api.onchange("property_id")
    def _onchange_property_id_clear_unit(self):
        for rec in self:
            rec.unit_id = False

    @api.onchange("unit_id")
    def _onchange_unit_id_fill_values(self):
        for rec in self:
            if rec.unit_id:
                rec.property_id = rec.unit_id.property_id
                rec.currency_id = rec.unit_id.currency_id or self.env.company.currency_id
                rec.rent_amount = rec.unit_id.rent_amount or 0.0
                rec.garage_slot_no = rec.unit_id.garage_slot_no or False

                rec.gas_meter_no = getattr(rec.unit_id, "fixed_gas_meter_no", False) or False
                rec.electric_meter_no = getattr(rec.unit_id, "fixed_electric_meter_no", False) or False
                rec.water_meter_no = getattr(rec.unit_id, "fixed_water_meter_no", False) or False
            else:
                rec.rent_amount = 0.0
                rec.garage_slot_no = False
                rec.gas_meter_no = False
                rec.electric_meter_no = False
                rec.water_meter_no = False

    # ----------------------------
    # Sync meters to unit immediately
    # ----------------------------
    def _sync_meters_to_unit(self):
        for rec in self:
            if not rec.unit_id:
                continue

            vals_unit = {}
            if "fixed_gas_meter_no" in rec.unit_id._fields:
                vals_unit["fixed_gas_meter_no"] = rec.gas_meter_no or False
            if "fixed_electric_meter_no" in rec.unit_id._fields:
                vals_unit["fixed_electric_meter_no"] = rec.electric_meter_no or False
            if "fixed_water_meter_no" in rec.unit_id._fields:
                vals_unit["fixed_water_meter_no"] = rec.water_meter_no or False

            if vals_unit:
                rec.unit_id.write(vals_unit)

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._sync_meters_to_unit()
        return records

    def write(self, vals):
        res = super().write(vals)
        meter_fields = {"gas_meter_no", "electric_meter_no", "water_meter_no", "unit_id"}
        if meter_fields.intersection(vals.keys()):
            self._sync_meters_to_unit()
        return res

    # ----------------------------
    # Validation
    # ----------------------------
    @api.constrains("unit_id", "state")
    def _check_unit_available_on_new(self):
        for rec in self:
            if rec.state == "new" and rec.unit_id and getattr(rec.unit_id, "status", False) == "occupied":
                raise ValidationError(_("This unit is already occupied. Choose another unit."))

    # ----------------------------
    # Buttons (your real methods)
    # ----------------------------
    def action_reject(self):
        for rec in self:
            if rec.state != "new":
                raise UserError(_("Only NEW applications can be rejected."))
            rec.state = "rejected"
        return {"type": "ir.actions.client", "tag": "reload"}

    def action_approve_and_create_occupancy(self):
        for rec in self:
            if rec.state != "new":
                raise UserError(_("Only NEW applications can be approved."))
            if not rec.unit_id:
                raise UserError(_("Please select a Unit first."))

            unit_status = getattr(rec.unit_id, "status", None)
            if unit_status and unit_status != "available":
                raise UserError(_("This unit is not available."))

            vals_unit = {}
            if rec.rent_amount:
                vals_unit["rent_amount"] = rec.rent_amount
            if rec.garage_slot_no:
                vals_unit["garage_slot_no"] = rec.garage_slot_no
            if vals_unit:
                rec.unit_id.write(vals_unit)

            rec._sync_meters_to_unit()

            tenant_partner = rec._get_or_create_tenant_partner()

            vals_occ = {
                "tenant_id": tenant_partner.id,
                "unit_id": rec.unit_id.id,
                "start_date": rec.move_in_date or fields.Date.today(),
                "rent_amount": float(rec.rent_amount or rec.unit_id.rent_amount or 0.0),
                "state": "active",
                "vehicle_number_plate": rec.vehicle_number_plate,
                "vehicle_type": rec.vehicle_type,
                "vehicle_brand_model": rec.vehicle_brand_model,
            }
            occupancy = self.env["rent.occupancy"].create(vals_occ)

            rec.write({
                "state": "approved",
                "occupancy_id": occupancy.id,
            })

            if "status" in rec.unit_id._fields:
                rec.unit_id.write({"status": "occupied"})

        return {"type": "ir.actions.client", "tag": "reload"}

    def action_print_application(self):
        self.ensure_one()
        report = self.env.ref(
            "tenant_management_system.action_report_rent_application_slip",
            raise_if_not_found=False
        )
        if not report:
            raise UserError(_("Report is not installed or XML ID is missing: action_report_rent_application_slip"))
        return report.report_action(self)

    # ----------------------------
    # ✅ Aliases to match your XML button names
    # (so Odoo will stop saying "not a valid action")
    # ----------------------------
    def action_approve_create_occupancy(self):
        return self.action_approve_and_create_occupancy()

    def action_print_slip(self):
        return self.action_print_application()

    # ----------------------------
    # Tenant helper
    # ----------------------------
    def _get_or_create_tenant_partner(self):
        self.ensure_one()
        Partner = self.env["res.partner"].sudo()

        if self.email:
            domain = [("email", "=", self.email)]
        elif self.phone:
            domain = [("phone", "=", self.phone)]
        else:
            domain = [("name", "=", self.name)]

        partner = Partner.search(domain, limit=1)

        vals = {
            "name": self.name,
            "phone": self.phone,
            "email": self.email,
            "is_tenant": True,
        }

        if "nid_passport" in Partner._fields:
            vals["nid_passport"] = self.nid_passport

        if not partner:
            partner = Partner.create(vals)
        else:
            update_vals = {
                "is_tenant": True,
                "phone": self.phone or partner.phone,
                "email": self.email or partner.email,
            }
            if "nid_passport" in Partner._fields:
                update_vals["nid_passport"] = self.nid_passport or getattr(partner, "nid_passport", False)
            partner.write(update_vals)

        return partner