from pydantic_settings import BaseSettings , SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file = ".env")

    database_url : str = "postgresql://postgres:postgres@localhost:5432/mini_baas"
    redis_url : str = "redis://localhost:6379/0"
    jwt_secret :str 
    access_token_ttl : int = 900
    refresh_token_ttl : int = 60*60*24*30
    rate_limit_capacity : int = 60
    rate_limit_per_sec : float = 20.0

settings = Settings()
