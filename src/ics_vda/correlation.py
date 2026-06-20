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
        self._pending: dict[str, Correlation] = {}

    def reserve(self, rmf_task_id: str, fleet: str, robot: str) -> Correlation:
        """Reserve the next correlation, returning it unchanged until committed."""
        if "" in (rmf_task_id, fleet, robot):
            raise ValueError("correlation identifiers cannot be empty")

        pending = self._pending.get(rmf_task_id)
        if pending is not None:
            self._validate_route(pending, fleet, robot)
            return pending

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
            self._validate_route(current, fleet, robot)
            correlation = Correlation(
                rmf_task_id=current.rmf_task_id,
                fleet=current.fleet,
                robot=current.robot,
                order_id=current.order_id,
                order_update_id=current.order_update_id + 1,
            )

        self._pending[rmf_task_id] = correlation
        return correlation

    def commit(self, rmf_task_id: str) -> Correlation:
        """Promote a pending correlation after its order is published."""
        try:
            correlation = self._pending.pop(rmf_task_id)
        except KeyError as error:
            raise ValueError(
                f"RMF task {rmf_task_id} has no pending correlation"
            ) from error

        self._correlations[rmf_task_id] = correlation
        return correlation

    def next(self, rmf_task_id: str, fleet: str, robot: str) -> Correlation:
        """Reserve and immediately commit the next correlation."""
        correlation = self.reserve(rmf_task_id, fleet, robot)
        self.commit(rmf_task_id)
        return correlation

    @staticmethod
    def _validate_route(
        correlation: Correlation, fleet: str, robot: str
    ) -> None:
        if (correlation.fleet, correlation.robot) != (fleet, robot):
            raise ValueError(
                f"RMF task {correlation.rmf_task_id} is already assigned to "
                f"{correlation.fleet}/{correlation.robot}"
            )
