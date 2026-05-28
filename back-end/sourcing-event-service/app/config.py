from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = Field(..., description="SQL Server connection string (mssql+pyodbc://...)")

    # JWT
    jwt_public_key: str = Field(..., description="RSA public key PEM string for JWT verification")
    jwt_issuer: str = Field(..., description="Expected JWT issuer claim")
    jwt_algorithm: str = Field("RS256", description="JWT signing algorithm")

    # Supplier Master Service (Service A)
    supplier_service_url: str = Field(..., description="Base URL of the Supplier Master Service")
    supplier_service_api_key: str = Field(..., description="X-Internal-Api-Key value for Service A calls")

    # Internal API
    internal_api_key: Optional[str] = Field(None, description="API key expected on incoming internal calls")

    # CORS
    allowed_origins: str = Field(
        "http://localhost:3001,http://localhost:3002",
        description="Comma-separated list of allowed CORS origins",
    )

    # Rate limiting (requests per minute, keyed by JWT sub)
    rate_limit_buyer: int = Field(100, description="Req/min for buyer endpoints")
    rate_limit_supplier_bids: int = Field(20, description="Req/min for supplier bid endpoints")
    rate_limit_invitations: int = Field(50, description="Req/min for invitation endpoints")

    # Observability
    otel_exporter_otlp_endpoint: Optional[str] = Field(None, description="OpenTelemetry OTLP gRPC endpoint")
    app_env: str = Field("local", description="Deployment environment: local | dev | staging | production")
    log_level: str = Field("INFO", description="Python logging level")

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }


@lru_cache
def get_settings() -> Settings:
    return Settings()
