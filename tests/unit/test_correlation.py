from dataclasses import FrozenInstanceError

import pytest

from ics_vda.correlation import Correlation, CorrelationRepository


def test_next_reuses_order_id_and_increments_order_update_id() -> None:
    repository = CorrelationRepository(uuid_factory=lambda: "order-1")

    first = repository.next("task-1", "fleet-1", "robot-1")
    second = repository.next("task-1", "fleet-1", "robot-1")

    assert first == Correlation("task-1", "fleet-1", "robot-1", "order-1", 0)
    assert second == Correlation("task-1", "fleet-1", "robot-1", "order-1", 1)


def test_new_tasks_get_different_order_ids() -> None:
    order_ids = iter(("order-1", "order-2"))
    repository = CorrelationRepository(uuid_factory=lambda: next(order_ids))

    first = repository.next("task-1", "fleet-1", "robot-1")
    second = repository.next("task-2", "fleet-1", "robot-1")

    assert first.order_id == "order-1"
    assert second.order_id == "order-2"
    assert first.order_id != second.order_id
    assert first.order_update_id == second.order_update_id == 0


def test_correlation_is_frozen_and_slotted() -> None:
    correlation = Correlation("task-1", "fleet-1", "robot-1", "order-1", 0)

    with pytest.raises(FrozenInstanceError):
        correlation.order_update_id = 1

    assert not hasattr(correlation, "__dict__")


@pytest.mark.parametrize(
    ("fleet", "robot"),
    [
        ("fleet-2", "robot-1"),
        ("fleet-1", "robot-2"),
    ],
)
def test_next_rejects_remapping_existing_task(fleet: str, robot: str) -> None:
    repository = CorrelationRepository(uuid_factory=lambda: "order-1")
    repository.next("task-1", "fleet-1", "robot-1")

    with pytest.raises(ValueError, match="task-1"):
        repository.next("task-1", fleet, robot)


@pytest.mark.parametrize(
    ("rmf_task_id", "fleet", "robot"),
    [
        ("", "fleet-1", "robot-1"),
        ("task-1", "", "robot-1"),
        ("task-1", "fleet-1", ""),
    ],
)
def test_next_rejects_empty_identifiers(
    rmf_task_id: str, fleet: str, robot: str
) -> None:
    repository = CorrelationRepository(uuid_factory=lambda: "order-1")

    with pytest.raises(ValueError, match="empty"):
        repository.next(rmf_task_id, fleet, robot)
