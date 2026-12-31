"""Runtime configuration read from the environment.

One Settings object is built at process start and passed down to the
store, cache, health probe, and HTTP layers. Nothing else in the
package reads os.environ directly, which keeps tests able to build a
fully offline configuration by constructing Settings by hand.
"""
import os
from dataclasses import dataclass

from .errors import ConfigError

DEFAULT_BATCH_SIZE = 500
DEFAULT_CACHE_TTL = 3600
DEFAULT_API_PORT = 8080


def _int_env(env, name, default):
    raw = env.get(name)
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except (TypeError, ValueError):
        raise ConfigError("%s must be an integer, got %r" % (name, raw))


@dataclass(frozen=True)
class Settings:
    pg_host: str = ""
    pg_port: int = 5432
    pg_database: str = "riskmig"
    pg_user: str = "riskmig"
    pg_password: str = "riskmig_local"
    redis_host: str = ""
    redis_port: int = 6379
    redis_db: int = 0
    api_host: str = "0.0.0.0"
    api_port: int = DEFAULT_API_PORT
    batch_size: int = DEFAULT_BATCH_SIZE
    cache_ttl: int = DEFAULT_CACHE_TTL
    require_live_infra: bool = False

    @property
    def live_db(self):
        return bool(self.pg_host)

    @property
    def live_cache(self):
        return bool(self.redis_host)

    def public_dict(self):
        """Configuration safe to expose on the health endpoint."""
        return {
            "live_db": self.live_db,
            "live_cache": self.live_cache,
            "batch_size": self.batch_size,
            "cache_ttl": self.cache_ttl,
            "require_live_infra": self.require_live_infra,
        }


def load_settings(env=None):
    env = os.environ if env is None else env
    settings = Settings(
        pg_host=env.get("PGHOST", "") or "",
        pg_port=_int_env(env, "PGPORT", 5432),
        pg_database=env.get("PGDATABASE", "riskmig") or "riskmig",
        pg_user=env.get("PGUSER", "riskmig") or "riskmig",
        pg_password=env.get("PGPASSWORD", "riskmig_local") or "",
        redis_host=env.get("REDIS_HOST", "") or "",
        redis_port=_int_env(env, "REDIS_PORT", 6379),
        redis_db=_int_env(env, "REDIS_DB", 0),
        api_host=env.get("API_HOST", "0.0.0.0") or "0.0.0.0",
        api_port=_int_env(env, "API_PORT", DEFAULT_API_PORT),
        batch_size=_int_env(env, "RISKMIG_BATCH_SIZE", DEFAULT_BATCH_SIZE),
        cache_ttl=_int_env(env, "RISKMIG_CACHE_TTL", DEFAULT_CACHE_TTL),
        require_live_infra=(env.get("REQUIRE_LIVE_INFRA", "") == "1"),
    )
    if settings.batch_size <= 0:
        raise ConfigError("batch size must be positive")
    if settings.cache_ttl <= 0:
        raise ConfigError("cache ttl must be positive")
    if not (0 < settings.api_port < 65536):
        raise ConfigError("api port out of range")
    return settings
