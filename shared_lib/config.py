"""
Base configuration shared by every CMS service. Each service should subclass
ServiceConfig and add its own fields. All settings are env-driven (12-factor),
so docker-compose is the canonical wiring point.

Created by: Mustafa Can Caliskan
Date: 2026-04-25
"""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceConfig(BaseSettings):
    """Common settings every CMS service consumes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    service_name: str = Field(..., description="Logical service name; used in logs and metrics")
    log_level: str = Field("INFO", description="Python logging level")

    metrics_port: int = Field(9100, description="Prometheus scrape port (HTTP)")
    metrics_addr: str = Field("0.0.0.0", description="Bind address for metrics HTTP")

    otel_endpoint: str = Field(
        "http://otel-collector:4317",
        description="OTLP gRPC endpoint for traces+metrics+logs",
        alias="OTEL_EXPORTER_OTLP_ENDPOINT",
    )

    cyclonedds_uri: str = Field(
        "file:///app/shared/cyclonedds.xml",
        description="CycloneDDS configuration URI",
        alias="CYCLONEDDS_URI",
    )
