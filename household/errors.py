"""Problems the service layer reports. Views turn them into a message or an API error."""


class ServiceError(Exception):
    """The action is not possible right now. The message is safe to show to the user."""

    status_code = 409


class InvalidInput(ServiceError):
    status_code = 400


class NotFound(ServiceError):
    """Missing, or not something this user may see. Both look the same from outside."""

    status_code = 404

    def __init__(self, message: str = "That page or record was not found."):
        super().__init__(message)
