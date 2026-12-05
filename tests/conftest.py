from decimal import localcontext

import pytest

from bondengine.precision import CONTEXT


@pytest.fixture(autouse=True)
def _same_precision_for_test_arithmetic():
    """Tests do their own Decimal arithmetic (tolerance checks, closed forms); give them the
    same context as the engine instead of relying on a global side effect."""
    with localcontext(CONTEXT):
        yield
