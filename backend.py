from __future__ import annotations

import parse_utilities
import preconfig

def backend_init():
    parse_utilities.initialize_queues()
    parse_utilities.initialize_database()
    preconfig.ensure_mineru_configured()
