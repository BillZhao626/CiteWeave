"""Sanitize pytest console/JUnit/captured logs before reporters see failed tests."""

import logging

import pytest

from citeweave.log_redaction import redact


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    report = outcome.get_result()
    if report.longrepr is not None:
        report.longrepr = redact(report.longreprtext)
    report.sections = [(name, redact(value)) for name, value in report.sections]


def pytest_configure(config):
    original = logging.getLogRecordFactory()

    def safe_record(*args, **kwargs):
        record = original(*args, **kwargs)
        record.msg, record.args = redact(record.getMessage()), ()
        if record.exc_info:
            record.exc_text = redact(logging.Formatter().formatException(record.exc_info))
        return record

    logging.setLogRecordFactory(safe_record)
    config.add_cleanup(lambda: logging.setLogRecordFactory(original))
