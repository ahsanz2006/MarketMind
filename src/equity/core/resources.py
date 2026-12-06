from collections.abc import Callable
from functools import wraps

from filelock import FileLock

from equity.core.config import get_settings


def heavy_work[**P, R](function: Callable[P, R]) -> Callable[P, R]:
    """Serialize direct heavy CLI work with the same host lease used by scheduled workers."""

    @wraps(function)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> R:
        state = get_settings().state_dir
        state.mkdir(parents=True, exist_ok=True)
        with FileLock(str(state / "heavy-job.lock"), timeout=0):
            return function(*args, **kwargs)

    return wrapped
