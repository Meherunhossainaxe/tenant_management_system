{
    "name": "Tenant Management System",
    "license": "LGPL-3",
    "version": "17.0.1.0.0",
    "category": "Real Estate",
    "depends": ["base", "mail", "website", "portal", "account"],
    "data": [
        # Security
        "security/security.xml",
        "security/ir.model.access.csv",

        # Data / sequences
        "data/maintenance_sequence.xml",
        "data/tms_dashboard_action.xml",
        "data/tms_dashboard_data.xml",
        "data/utility_bill_sequence.xml",
        "data/rent_payment_sequence.xml",
        "data/rent_utility_bill_sequence.xml",

       
        # Actions / Menu
        "views/actions.xml",
        "views/menu.xml",

        # Views
        "views/rent_property_views.xml",
        "views/rent_property_server_actions.xml",
        "views/rent_unit_views.xml",
        "views/rent_utility_bill_views.xml",
        "views/rent_application_views.xml",
        "views/rent_occupancy_views.xml",
        "views/rent_payment_views.xml",
        "views/rent_maintenance_views.xml",
        "views/tms_dashboard_views.xml",
        "views/account_move_views.xml",

        "reports/property_units_report.xml",
       "reports/rent_application_report.xml",
       "reports/rent_application_report_template.xml",
       "reports/rent_payment_receipt.xml",
    ],
    "application": True,
    "installable": True,
}