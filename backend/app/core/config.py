"""Every threshold and secret comes from here, and so from environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent
MODEL = "rfdetr_small_mixed.int8.onnx"
SECOND_LOOK = "clip_vit_b16_vision.int8.onnx"


def weights(name: str) -> Path:
    """The release copies the models into backend/, because Vercel packs only that folder."""
    return next((p for p in [BACKEND / "weights" / name] if p.exists()), ROOT / "ml/weights" / name)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_env: str = "development"
    release: str = "dev"
    database_url: str = "postgresql+psycopg://postgres:postgres@127.0.0.1:54322/postgres"
    db_pool_size: int = 5
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    # Only for projects still on the legacy shared secret; asymmetric keys come from JWKS.
    supabase_jwt_secret: str = ""
    cors_origins: str = "http://localhost:5173"
    sentry_dsn: str = ""
    behind_vercel: bool = False  # set by the release workflow
    cron_secret: str = ""  # Vercel sends it with the daily upkeep call

    # Evidence photos: "supabase", or "local" for development and tests
    storage_backend: str = "supabase"
    local_storage_dir: Path = ROOT / ".local-storage"
    signed_url_seconds: int = 600

    # Uploads
    max_image_bytes: int = 4 * 1024 * 1024  # Vercel refuses requests above 4.5 MB
    max_image_pixels: int = 25_000_000
    max_batch_frames: int = 20
    max_report_images: int = 6  # sent on purpose from the website, all of one place

    # Detection
    model_path: Path = weights(MODEL)
    confidence_threshold: float = Field(0.5, ge=0, le=1)
    nms_iou: float = Field(0.45, ge=0, le=1)
    inference_threads: int = 0  # 0 = let the runtime decide
    second_look_path: Path = weights(SECOND_LOOK)
    # A complaint is marked doubtful when the second model believes "pothole" less than this. 0 turns that model off.
    doubt_below: float = Field(0.2, ge=0, le=1)
    # On foot, a picture in which the detector finds nothing still counts when the second model believes this much
    # that it shows a pothole. Above 1 turns this off.
    close_up_score: float = Field(0.6, gt=0)
    close_up_outline: float = Field(0.1, ge=0, le=1)  # the detector's weak box is good enough to show where it is

    # Temporal confirmation
    confirm_hits: int = Field(2, ge=1)
    track_max_gap_s: float = 6.0
    track_max_move_m: float = 40.0
    track_min_iou: float = 0.1
    track_max_centre_distance: float = 0.35  # fraction of the frame
    duplicate_frame_bits: int = 3  # hash bits that may differ between "identical" frames

    # GPS
    max_gps_accuracy_m: float = 30.0
    max_gps_age_s: float = 5.0  # between the frame and its GPS fix
    max_frame_age_days: int = 14
    max_clock_skew_s: float = 120.0

    # Duplicates
    duplicate_search_radius_m: float = Field(50.0, ge=1, le=500)
    duplicate_sure_radius_m: float = 10.0
    duplicate_image_similarity: float = Field(0.85, ge=0, le=1)

    # Severity: estimated from the picture, never a measured depth
    severity_medium_score: float = 0.35
    severity_high_score: float = 0.65
    severity_full_area: float = 0.12  # a box this share of the frame scores 1.0 for size
    severity_full_width: float = 0.5

    # Reverse geocoding
    geocoder_enabled: bool = True
    geocoder_url: str = "https://nominatim.openstreetmap.org/reverse"
    geocoder_user_agent: str = "pothole-detection-platform/1.0"
    geocoder_min_interval_s: float = 1.1  # the public server allows one request a second

    # Rate limits, per minute
    rate_auth_per_min: int = 10
    rate_frames_per_min: int = 120
    rate_write_per_min: int = 60
    rate_reports_per_min: int = 10
    rate_read_per_min: int = 240

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @model_validator(mode="after")
    def check_production(self) -> "Settings":
        if self.severity_medium_score >= self.severity_high_score:
            raise ValueError("severity_medium_score must be below severity_high_score")
        if self.duplicate_sure_radius_m > self.duplicate_search_radius_m:
            raise ValueError("duplicate_sure_radius_m must not exceed duplicate_search_radius_m")
        if self.is_production:
            missing = [n for n in ("supabase_url", "supabase_publishable_key", "supabase_secret_key") if not getattr(self, n)]
            if missing:
                raise ValueError(f"production needs: {', '.join(missing)}")
            if self.storage_backend != "supabase":
                raise ValueError("production must use supabase storage")
            if "*" in self.cors_origins:
                raise ValueError("production CORS must name its origins")
            if self.behind_vercel and len(self.cron_secret) < 16:
                raise ValueError("production on Vercel needs a cron_secret of at least 16 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
