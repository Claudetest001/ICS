"""Correlation between RMF tasks and VDA5050 orders."""

from collections.abc import Callable
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True, slots=True)
class Correlation:
    """The VDA5050 order identity assigned to an RMF task."""

    rmf_task_id: str
    fleet: str
    robot: str
    order_id: str
    order_update_id: int


class CorrelationRepository:
    """In-memory correlation state keyed by RMF task ID."""

    def __init__(self, uuid_factory: Callable[[], object] = uuid4) -> None:
        self._uuid_factory = uuid_factory
        self._correlations: dict[str, Correlation] = {}

    def next(self, rmf_task_id: str, fleet: str, robot: str) -> Correlation:
        """Return the next VDA order update correlation for an RMF task."""
        if "" in (rmf_task_id, fleet, robot):
            raise ValueError("correlation identifiers cannot be empty")

        current = self._correlations.get(rmf_task_id)
        if current is None:
            correlation = Correlation(
                rmf_task_id=rmf_task_id,
                fleet=fleet,
                robot=robot,
                order_id=str(self._uuid_factory()),
                order_update_id=0,
            )
        else:
            if (current.fleet, current.robot) != (fleet, robot):
                raise ValueError(
                    f"RMF task {rmf_task_id} is already assigned to "
                    f"{current.fleet}/{current.robot}"
                )
            correlation = Correlation(
                rmf_task_id=current.rmf_task_id,
                fleet=current.fleet,
                robot=current.robot,
                order_id=current.order_id,
                order_update_id=current.order_update_id + 1,
            )

        self._correlations[rmf_task_id] = correlation
        return correlation
