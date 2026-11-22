"""The last-resort net (DESIGN §3 step 3, "Never a crash").

Every public entry point of the generator catches an unexpected exception, logs it with its traceback and
returns a clean failure instead. The net is off while tests run, so a bug still fails its test loudly; a test
that wants to see the net turns it on with override_settings(GENERATOR_NET_IN_TESTS=True), the same idea as
llm.py's LLM_CALLS_IN_TESTS.
"""

import logging

from django.conf import settings

log = logging.getLogger("challenges.generator")
INTERNAL = "INTERNAL"  # the check code of a Result made from a crash; it is not one of the gate's G-numbers


def net_on():
    """Is the net catching exceptions? Off while tests run, unless a test asks for it."""
    return not (settings.RUNNING_TESTS and not getattr(settings, "GENERATOR_NET_IN_TESTS", False))


def describe(exc):
    return f"{type(exc).__name__}: {str(exc)[:120]}"


def log_crash(where, exc):
    log.error("generator crashed in %s: %s", where, describe(exc), exc_info=exc)
