"""
Shared library for all CMS services. Houses DDS message types, transport
bootstrap helpers, telemetry initialisation, structured logging, and base
configuration. Service code should depend on this package and never on
another service.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from shared_lib.config import ServiceConfig
from shared_lib.dds_io import DdsBus
from shared_lib.logging_config import configure_logging, get_logger
from shared_lib.telemetry import init_telemetry

__all__ = [
    "DdsBus",
    "ServiceConfig",
    "configure_logging",
    "get_logger",
    "init_telemetry",
]
