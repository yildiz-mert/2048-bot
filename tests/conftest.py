"""Pytest configuration: register the ``slow`` marker."""


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: long-running tests (deselect with -m 'not slow')")
