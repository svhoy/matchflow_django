from .cache import get_status, set_status
from django.utils import timezone

# NOTE: The actual logic for determining a discipline's status depends on your data model.
# The following is a skeleton that demonstrates how the cache helper can be used.
# Replace the placeholder checks with your real database queries.

def get_discipline_status(tournament, discipline):
    """Return the current status of *discipline* within *tournament*.

    Parameters
    ----------
    tournament: an object with a ``name`` attribute used as the cache sub‑folder.
    discipline: an object with ``id`` and ``name`` attributes and any
        helper methods that indicate the current phase.

    The function first looks up a cached value. If not found it performs the
    calculation (the logic below is a placeholder) and then stores the
    result in the cache.
    """
    cache_status = get_status(tournament.name, str(discipline.id))
    if cache_status is not None:
        return cache_status

    # ----- placeholder calculation -----
    # 1. Determine if the draw has been made.
    #    Assume ``discipline.draw_made`` is a boolean flag.
    if getattr(discipline, "draw_made", False) is False:
        status = "start"
    else:
        # 2. Check if any matches are still in progress.
        if hasattr(discipline, "matches_in_progress") and discipline.matches_in_progress():
            status = "running"
        else:
            # 3. Check if all matches (including finals) are finished.
            if hasattr(discipline, "matches_finished") and discipline.matches_finished():
                # 4. Finally, check if a certificate has been generated.
                if hasattr(discipline, "certificate_exists") and discipline.certificate_exists():
                    status = "end"
                else:
                    status = "finished"
            else:
                status = "running"
    # ----- end placeholder -----

    set_status(tournament.name, str(discipline.id), status)
    return status
