"""Runtime configuration, read from the environment."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings for the merged backend.

    Every value can be set from the environment with the ``FU_`` prefix, for
    example ``FU_DATABASE_URL``.
    """

    model_config = SettingsConfigDict(env_prefix="FU_", env_file=".env", extra="ignore")

    app_name: str = "Fitness Unified"
    api_version: str = "0.1.0"
    root_path: str = "/api/v1"

    database_url: str = "postgresql+psycopg://fitness:fitness@localhost:5432/fitness"

    # Signing material. One secret derives two independent keys, one per token
    # kind, so an access token can never be replayed as a refresh token.
    secret_key: str = "dev-only-change-me"

    access_token_minutes: int = 15
    refresh_token_days: int = 7
    session_idle_hours: int = 72
    session_absolute_hours: int = 720

    issuer: str = "http://localhost:8080"
    # How an imported file's climb is measured. "per_step" is the rule the GPX reader has always
    # used (a single sample has to clear climb_threshold); "hysteresis" counts a climb once it
    # clears the threshold from the last counted point. The default is deliberately today's
    # behaviour: changing it changes every new import, so it waits for a decision.
    climb_rule: str = "per_step"
    climb_threshold: float | None = None


    # Capacitor's Android WebView origin is https://localhost. The Vite dev
    # server is listed so the SPA can be developed against a live API.
    allowed_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://localhost",
        "capacitor://localhost",
    ]

    # openGym's invite-only switch: with it on, a sign-up needs a code an
    # admin made. Off by default, as openGym ships it.
    invite_only: bool = False

    # Trainers and gyms (docs/TRAINERS.md). On by default: the member's side and the
    # trainer's dashboard are built end to end, and openGym's own screens for them are
    # what the app shows. Set FU_TRAINERS=0 to hide every trace of the feature.
    trainers: bool = True

    # The Coach: openGym's own module, run as a separate service (coach/). Empty
    # means this instance has no Coach, and its screens say so.
    coach_url: str = ""
    coach_secret: str = ""

    # Sign in with an identity provider (OIDC). Empty issuer or client id means
    # this instance has none, and its sign-in screen shows no SSO button.
    oidc_issuer: str = ""
    oidc_client_id: str = ""
    oidc_client_secret: str = ""
    oidc_scopes: str = "openid profile email"
    oidc_groups_claim: str = "groups"
    oidc_allowed_groups: str = ""
    oidc_label: str = "SSO"
    oidc_only: bool = False

    data_dir: str = "/data"
    exercise_catalogue: str = ""

    # The place an activity started from (docs/PARITY-PLAN.md, stage 3). Off means
    # no lookups at all and every activity keeps an empty place.
    geocode_enabled: bool = True
    # Nominatim's usage policy asks for an identifying agent with a way to reach
    # whoever runs the instance. Put a real contact here before a public deployment.
    geocode_user_agent: str = "strivue/0.1 (+https://github.com/lakshanmodules/fitness-unified)"
    # One request a second, as the policy asks, with a little on top so the gap is
    # never under a second on the wire.
    geocode_min_interval_s: float = 1.1
    geocode_timeout_s: float = 5.0

    # Deliverable size limits, in bytes.
    max_upload_bytes: int = 50 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return the process settings."""

    return Settings()
