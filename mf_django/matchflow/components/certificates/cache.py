from matchflow_django.mf_django.matchflow.utils.cache_handler import CacheHandler
from django.utils import timezone

# Helper to create a CacheHandler for a specific tournament and filename

def _cache_for_tournament(tournament_name: str) -> CacheHandler:
    """Return a CacheHandler instance that stores status for disciplines.

    The cache file will be located at ``cache/{tournament_name}/disciplines_status.json``
    with a TTL of 5 minutes (300 s). This is sufficient for UI updates while
    keeping the cache fresh.
    """
    return CacheHandler(tournament_name, "disciplines_status", ttl=300)


def get_status(tournament_name: str, discipline_id: str) -> str | None:
    """Return cached status for a discipline.

    Parameters
    ----------
    tournament_name:
        Name of the tournament (used as the sub‑directory in the cache).
    discipline_id:
        Identifier of the discipline (string key used in the JSON map).
    """
    cache = _cache_for_tournament(tournament_name)
    data = cache.get()
    if data and discipline_id in data:
        return data[discipline_id].get("status")
    return None


def set_status(tournament_name: str, discipline_id: str, status: str) -> None:
    """Persist a status value for a discipline.

    The cache is written atomically via :pymeth:`CacheHandler.set`.
    """
    cache = _cache_for_tournament(tournament_name)
    data = cache.get() or {}
    data[discipline_id] = {"status": status, "updated_at": timezone.now().isoformat()}
    cache.set(data)
