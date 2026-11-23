"""Redis client dùng chung. Mọi state (rate limit, cost, history) nằm ở đây — instance không giữ state."""
import logging
import redis
from app.config import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None


def get_redis() -> redis.Redis | None:
    """Trả về client Redis, hoặc None khi REDIS_URL trống (chỉ dành cho dev 1 instance)."""
    global _client
    if not settings.redis_url:
        return None
    if _client is None:
        _client = redis.from_url(settings.redis_url, decode_responses=True,
                                 socket_connect_timeout=2, socket_timeout=2)
    return _client


def redis_ok() -> bool:
    r = get_redis()
    if r is None:
        return False
    try:
        return bool(r.ping())
    except redis.RedisError:
        return False
