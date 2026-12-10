"""Basic smoke tests for PYQPilot package."""

import pyqpilot


def test_package_imports() -> None:
    """Verify the core package can be imported."""
    assert pyqpilot is not None
