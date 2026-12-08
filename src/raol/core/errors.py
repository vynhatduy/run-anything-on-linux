class LifecycleExecutionError(RuntimeError):
    pass


class LifecycleTeardownError(RuntimeError):
    def __init__(
        self,
        errors: tuple[tuple[str, Exception], ...],
        message: str | None = None,
    ) -> None:
        self.errors = errors
        summary = ", ".join(f"{step}: {exc}" for step, exc in errors)
        super().__init__(message or f"Lifecycle teardown failed: {summary}")


class SnapshotError(RuntimeError):
    pass


class ProvisioningError(RuntimeError):
    pass
