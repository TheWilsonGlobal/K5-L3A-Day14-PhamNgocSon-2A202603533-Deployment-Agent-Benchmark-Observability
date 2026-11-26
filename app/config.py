"""Production config — 12-Factor: tất cả từ environment variables."""
import os
import logging
from dataclasses import dataclass, field


def on_cloud_platform() -> bool:
    """Render đặt RENDER=true, Railway đặt RAILWAY_ENVIRONMENT_NAME."""
    return bool(os.getenv("RENDER") or os.getenv("RAILWAY_ENVIRONMENT_NAME"))


@dataclass
class Settings:
    # Server
    host: str = field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "8000")))
    environment: str = field(default_factory=lambda: os.getenv(
        "ENVIRONMENT", "production" if on_cloud_platform() else "development"))
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "false").lower() == "true")
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())

    # App
    app_name: str = field(default_factory=lambda: os.getenv("APP_NAME", "Production AI Agent"))
    app_version: str = field(default_factory=lambda: os.getenv("APP_VERSION", "1.0.0"))

    # LLM
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))

    # Security
    agent_api_key: str = field(default_factory=lambda: os.getenv("AGENT_API_KEY", "dev-key-change-me"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-jwt-secret"))
    allowed_origins: list = field(
        default_factory=lambda: os.getenv("ALLOWED_ORIGINS", "*").split(",")
    )

    # Rate limiting
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.getenv("RATE_LIMIT_PER_MINUTE", "10"))
    )

    # Budget (per user, per calendar month)
    monthly_budget_usd: float = field(
        default_factory=lambda: float(os.getenv("MONTHLY_BUDGET_USD", "10.0"))
    )
    price_input_per_1k: float = field(
        default_factory=lambda: float(os.getenv("PRICE_INPUT_PER_1K", "0.00015"))
    )
    price_output_per_1k: float = field(
        default_factory=lambda: float(os.getenv("PRICE_OUTPUT_PER_1K", "0.0006"))
    )

    # Storage
    redis_url: str = field(default_factory=lambda: os.getenv("REDIS_URL", ""))

    def validate(self):
        logger = logging.getLogger(__name__)
        # Fail closed: trên cloud, thiếu cấu hình thì KHÔNG khởi động, kể cả khi ENVIRONMENT bị đặt sai
        if self.environment == "production" or on_cloud_platform():
            problems = []
            if not self.agent_api_key or "change-me" in self.agent_api_key:
                problems.append("AGENT_API_KEY")
            if not self.jwt_secret or "dev-jwt-secret" in self.jwt_secret:
                problems.append("JWT_SECRET")
            if not self.redis_url:
                problems.append("REDIS_URL")
            if problems:
                raise ValueError(f"Must be set (non-default) in production: {', '.join(problems)}")
        if not self.openai_api_key:
            logger.warning("OPENAI_API_KEY not set — using mock LLM")
        return self


settings = Settings().validate()
