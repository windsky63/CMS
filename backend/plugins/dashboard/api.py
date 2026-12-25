"""Public dashboard contract, version 1. Internal services are private."""
from .services.dashboard_access import dashboard_permissions, require_dashboard_access
from .services.data_dashboard_schema import DASHBOARD_TOOL_DEFINITIONS
from .services.boards import read as read_board, save as save_board, results as query_board, drill as drill_board


def provision_board(project, page_id, widgets, *, version=1):
    """Trusted plugin initialization; append defaults without replacing user widgets."""
    from .services.boards import provision
    return provision(project, page_id, widgets, version=version)
