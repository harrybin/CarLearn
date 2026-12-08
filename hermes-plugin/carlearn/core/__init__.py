"""Hermes-independent core of the LearnOnTheRoad plugin.

Imported by the Hermes tool handlers (gateway process) and by ``dashboard/plugin_api.py``
(dashboard process). Both share state only through files under the plugin data directory,
because the gateway and the dashboard may run in separate containers on the same volume.
"""

from .service import CarLearnService, LearnOnTheRoadService, ServiceError
from .settings import Settings

__all__ = ["CarLearnService", "LearnOnTheRoadService", "ServiceError", "Settings"]
