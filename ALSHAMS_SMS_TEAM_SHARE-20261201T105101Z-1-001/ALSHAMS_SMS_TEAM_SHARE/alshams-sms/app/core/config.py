from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """
    Central app configuration. Values load from environment variables
    or a .env file at project root (see .env.example).
    """
    APP_NAME: str = "AlShams School Management System"
    ENVIRONMENT: str = "development"

    # Database
    DATABASE_URL: str = "sqlite:///./alshams.db"
    # For production, switch to something like:
    # DATABASE_URL: str = "postgresql://user:password@localhost:5432/alshams_sms"

    # Auth
    SECRET_KEY: str = "change-this-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 12  # 12 hours

    # Shared secret the on-site biometric sync agent presents via X-Device-Key
    # when pushing attendance logs to /attendance/device-log (no user JWT there).
    DEVICE_API_KEY: str = "change-this-device-key"

    class Config:
        env_file = ".env"


settings = Settings()
