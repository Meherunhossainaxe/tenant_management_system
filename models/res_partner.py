from odoo import models, fields

class ResPartner(models.Model):
    _inherit = "res.partner"

    is_tenant = fields.Boolean(string="Is Tenant", default=False)
    nid_passport = fields.Char(string="NID/Passport")
