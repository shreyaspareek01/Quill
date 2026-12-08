from pydantic_settings import BaseSettings
from typing import Optional

class Settings(BaseSettings):
    database_url: str
    jwt_secret_key: str
    algorithm: str
    access_token_expire_minutes: int
    cloudinary_cloud_name: Optional[str] = None
    cloudinary_api_key: Optional[str] = None
    cloudinary_api_secret: Optional[str] = None
    groq_api_key: Optional[str] = None
    gemini_api_key: Optional[str] = None
    hf_api_key: Optional[str] = None
    google_client_id: Optional[str] = None

    # Groq retires model IDs without warning (llama-3.1-8b-instant was removed
    # and began returning HTTP 404 model_not_found). Keep the ID in one place
    # so a future swap is a single edit rather than six.
    groq_model: str = "qwen/qwen3.8-27b"

    # Hugging Face retired text-to-image on the "hf-inference" provider in July
    # 2025 (that provider is now CPU-only), which made FLUX.1-schnell return
    # HTTP 410. The model itself is still live on third-party providers that HF
    # routes to, so the image model and its provider are configured here.
    hf_image_model: str = "black-forest-labs/FLUX.1-schnell"
    hf_image_provider: str = "fal-ai"

    class Config:
        env_file = ".env"

settings = Settings()