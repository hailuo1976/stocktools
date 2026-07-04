"""Error handling and exception management.

Defines a small exception hierarchy and a ``retry_on_network`` decorator
that handles:

* transient network errors (``requests.ConnectionError``, ``Timeout``)
* HTTP 429 rate-limit responses with exponential backoff
* tushare permission/limit errors (code-based detection)

The goal is one shared retry path so the fetcher layer can stay focused
on data shaping.
"""
from __future__ import annotations

import functools
import logging
import random
import time
from typing import Any, Callable, Tuple, Type

log = logging.getLogger("stocktools.errors")


# --- exception hierarchy ---------------------------------------------------
class StocktoolsError(Exception):
    """Base class for every error raised by this demo."""


class NetworkError(StocktoolsError):
    """Wrapped network/transport error."""


class RateLimitError(StocktoolsError):
    """API returned a rate-limit (429 or tushare code 5000/5001)."""


class PermissionError_(StocktoolsError):
    """tushare token lacks permission for the requested endpoint."""


class DataUnavailable(StocktoolsError):
    """Ticker/code is valid but no rows were returned."""


class TushareUnavailable(StocktoolsError):
    """No ``TUSHARE_TOKEN`` configured."""


# --- decorator -------------------------------------------------------------
def retry_on_network(
    max_attempts: int = 3,
    base_delay: float = 0.8,
    backoff_factor: float = 2.0,
    jitter: float = 0.3,
    caught: Tuple[Type[BaseException], ...] = (
        NetworkError,
        RateLimitError,
    ),
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Retry with exponential backoff + jitter on transient errors.

    ``RateLimitError`` always forces at least one retry; permission/data
    errors are re-raised immediately.
    """

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            attempt, delay = 1, base_delay
            while True:
                try:
                    return fn(*args, **kwargs)
                except caught as exc:
                    if attempt >= max_attempts:
                        log.warning(
                            "%s failed after %d attempts: %s",
                            fn.__name__, attempt, exc,
                        )
                        raise
                    sleep_for = delay + random.uniform(0, jitter)
                    log.info(
                        "%s: attempt %d/%d failed (%s); sleeping %.2fs",
                        fn.__name__, attempt, max_attempts, exc, sleep_for,
                    )
                    time.sleep(sleep_for)
                    delay *= backoff_factor
                    attempt += 1

        return wrapper

    return decorator


# --- tushare error translation --------------------------------------------
def classify_tushare_error(err: Exception) -> StocktoolsError:
    """Map a tushare API error to one of our error types.

    tushare's interface exposes the error code on ``err.code`` and a
    message on ``err.msg``. We translate known codes:
        5000/5001/5002 -> rate limit
        40001/40002    -> permission denied
        anything else  -> generic
    """
    code = getattr(err, "code", None)
    msg = getattr(err, "msg", str(err))
    if code in (5000, 5001, 5002):
        return RateLimitError(f"tushare rate limit ({code}): {msg}")
    if code in (40001, 40002):
        return PermissionError_(f"tushare permission denied ({code}): {msg}")
    return StocktoolsError(f"tushare error ({code}): {msg}")
