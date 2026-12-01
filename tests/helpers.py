"""Shared by the desktop tests: device fakes, a loader for project modules,
and builders for simulated ResRobot answers.

The answers' shape follows the documented ResRobot format, but the routes,
times and lines are made up.
"""

import importlib.util
import os
import sys
import types
import typing


class RealNetworkUsed(BaseException):
    """Raised if a test tries a real request. It derives from BaseException
    so no error handling in the code under test can hide it."""


def _real_network_get(*_args: object, **_kwargs: object) -> None:
    raise RealNetworkUsed


# Device-only modules that journeyplanner imports: 'requests' is replaced so
# no test can reach the internet, 'debug_log' so the log can be checked.
LOG_LINES = []
sys.modules['requests'] = types.SimpleNamespace(get=_real_network_get)
sys.modules['debug_log'] = types.SimpleNamespace(log=LOG_LINES.append)


def load_project_module(name: str) -> types.ModuleType:
    """Import project/<name>.py on desktop Python.

    Python 3.12 and 3.13 evaluate type hints when a function is defined
    (MicroPython ignores them), so the names that are only imported for the
    type checker are given to the module first. project/ is not put on the
    import path, so the local secrets.py with the real keys is never loaded.
    """
    if name in sys.modules:
        return sys.modules[name]
    path = os.path.join(os.path.dirname(__file__), '..', 'project', name + '.py')
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    module.Callable = typing.Callable
    module.Any = typing.Any
    module.StopID = int
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


DATE = '2026-12-01'


def stop(name: str, time: str, date: str = DATE) -> dict:
    return {'name': name, 'extId': '740000000', 'date': date, 'time': time + ':00'}


def ride(start: str, dep: str, end: str, arr: str, line: str = '1') -> dict:
    """A ride leg; times are 'HH:MM'."""
    return {
        'type': 'JNY',
        'name': 'Bus ' + line,
        'Origin': stop(start, dep),
        'Destination': stop(end, arr),
        'Product': [{'name': 'Bus ' + line, 'num': line}],
    }


def walk(start: str, dep: str, end: str, arr: str, kind: str = 'WALK') -> dict:
    return {'type': kind, 'Origin': stop(start, dep), 'Destination': stop(end, arr)}


def answer(*trips: list) -> dict:
    """A ResRobot answer. Each trip is a list of legs."""
    return {'Trip': [{'LegList': {'Leg': legs}} for legs in trips]}


def direct(dep: str, arr: str, line: str = '1') -> list:
    return [ride('Gräsvik', dep, 'Lyckeby', arr, line)]


def at(time: str) -> str:
    return DATE + ' ' + time
