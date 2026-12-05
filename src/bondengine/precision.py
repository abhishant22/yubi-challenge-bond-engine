"""Fixed-precision Decimal context shared by every engine module."""
from __future__ import annotations

from decimal import ROUND_HALF_EVEN, Context, localcontext
from functools import wraps

# Decimal precision is PER-THREAD in Python. Setting getcontext().prec once at import only
# affects the importing thread, so worker threads (e.g. the web server's) silently fell back
# to 28 digits. Every public entry point therefore runs inside this explicit context.
CONTEXT = Context(prec=40, rounding=ROUND_HALF_EVEN)


def precise(fn):
    """Run `fn` under the engine's fixed precision context, on any thread."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        with localcontext(CONTEXT):
            return fn(*args, **kwargs)
    return wrapper

