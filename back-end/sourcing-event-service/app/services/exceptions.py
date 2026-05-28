"""Service-layer domain exceptions.

Routers catch these and map them to the standard HTTP error response shape.
"""


class ServiceError(Exception):
    """Base for all service-layer errors."""


class NotFoundError(ServiceError):
    """Requested resource does not exist (or is not visible to this actor)."""

    def __init__(self, resource: str, resource_id) -> None:
        self.resource = resource
        self.resource_id = resource_id
        super().__init__(f"{resource} '{resource_id}' not found")


class ForbiddenError(ServiceError):
    """Actor does not have permission to perform this action."""

    def __init__(self, detail: str = "Forbidden") -> None:
        super().__init__(detail)


class ConflictError(ServiceError):
    """Operation conflicts with current state (e.g. duplicate invitation)."""

    def __init__(self, detail: str, code: str = "CONFLICT") -> None:
        self.code = code
        super().__init__(detail)


class InvalidTransitionError(ServiceError):
    """Attempted event-status transition is not permitted by the state machine."""

    def __init__(self, from_status: str, to_status: str) -> None:
        self.from_status = from_status
        self.to_status = to_status
        super().__init__(
            f"Cannot transition event from '{from_status}' to '{to_status}'"
        )


class BusinessRuleError(ServiceError):
    """A domain business rule was violated."""

    def __init__(self, detail: str, code: str = "BUSINESS_RULE_VIOLATION") -> None:
        self.code = code
        super().__init__(detail)
