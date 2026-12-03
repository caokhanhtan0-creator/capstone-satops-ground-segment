"""Flag adapter connecting health-monitoring/health_check.py to anomaly-assistant."""
from evidence import adapt_health_check_flags, select_incident_context

__all__ = ["adapt_health_check_flags", "select_incident_context"]
