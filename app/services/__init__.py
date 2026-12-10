"""Domain service layer exceptions and exports."""


class ServiceError(Exception):
    """Raised by service methods with an appropriate HTTP status code."""

    def __init__(self, message, status_code=400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
