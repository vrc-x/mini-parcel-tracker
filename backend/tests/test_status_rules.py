import pytest
from app.main import valid_transition
from app.models import ParcelStatus

@pytest.mark.parametrize(("current", "target", "allowed"), [
    (ParcelStatus.PENDING, ParcelStatus.PACKED, True),
    (ParcelStatus.PENDING, ParcelStatus.SHIPPED, False),
    (ParcelStatus.PACKED, ParcelStatus.CANCELLED, True),
    (ParcelStatus.SHIPPED, ParcelStatus.CANCELLED, False),
    (ParcelStatus.DELIVERED, ParcelStatus.SHIPPED, False),
    (ParcelStatus.CANCELLED, ParcelStatus.PENDING, False),
])
def test_status_transition_rules(current, target, allowed):
    assert valid_transition(current, target) is allowed
