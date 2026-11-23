class AppError(Exception):
    """A problem the client should see. main.py turns it into a JSON response."""

    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def bad_request(detail: str) -> AppError:
    return AppError(400, detail)


def unauthorized(detail: str = "Please sign in.") -> AppError:
    return AppError(401, detail)


def forbidden(detail: str = "You do not have access to that.") -> AppError:
    return AppError(403, detail)


def not_found(detail: str = "Not found.") -> AppError:
    return AppError(404, detail)


def conflict(detail: str) -> AppError:
    return AppError(409, detail)
