"""Find the journey that arrives first, using the ResRobot v2.1 route planner."""

import json
import secrets

import requests  # urequests for micropython
from debug_log import log

TYPE_CHECKING = False
if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from data import StopID

# getattr: a secrets.py without this line must not crash the whole app
RESROBOT_API_KEY = getattr(secrets, 'RESROBOT_API_KEY', '')

# format=json because the default is XML. No date or time is sent, so
# ResRobot searches from "now" (the device clock is never set). numF is the
# number of alternatives (1-6). passlist=0 leaves out the stops passed on the
# way, which keeps the answer small.
TRIP_URL = (
    'https://api.resrobot.se/v2.1/trip?format=json&originId=%s&destId=%s'
    '&numF=5&passlist=0&accessId=%s'
)
REQUEST_TIMEOUT_S = 10

# A ride on a vehicle, a walk, and a transfer within a station
LEG_TYPES = ('JNY', 'WALK', 'TRSF')

# What reading an alternative with missing or invalid data can raise. A named
# tuple, because the formatter rewrites 'except (A, B):' into Python 3.14
# syntax that MicroPython cannot run.
BAD_DATA_ERRORS = (KeyError, IndexError, TypeError, AttributeError, ValueError)


class JourneyError(Exception):
    """No journey can be shown. The message is meant for the user."""


class JourneyLeg:
    """One part of a journey, read from a ResRobot leg.

    Raises one of BAD_DATA_ERRORS if the leg is incomplete or invalid.
    """

    kind: str  # One of LEG_TYPES
    from_stop: str
    to_stop: str
    departure: str  # 'YYYY-MM-DD HH:MM'
    arrival: str
    line: str  # Vehicle name, '' for walks and transfers

    def __init__(self, leg: dict[str, Any]):
        if leg['type'] not in LEG_TYPES:
            raise ValueError('unknown leg type')
        self.kind = str(leg['type'])
        self.from_stop, self.departure = _read_stop(leg['Origin'])
        self.to_stop, self.arrival = _read_stop(leg['Destination'])
        self.line = _vehicle_name(leg) if self.is_ride() else ''

    def is_ride(self) -> bool:
        return self.kind == 'JNY'


class Journey:
    """A complete journey: its legs in order, and a summary."""

    legs: list[JourneyLeg]
    rides: list[JourneyLeg]  # rides[1:] start at the stops where the user changes
    changes: int
    departure: str  # 'YYYY-MM-DD HH:MM' of the first leg
    arrival: str  # 'YYYY-MM-DD HH:MM' of the last leg

    def __init__(self, legs: list[JourneyLeg]):
        self.legs = legs
        self.rides = [leg for leg in legs if leg.is_ride()]
        self.changes = max(len(self.rides) - 1, 0)
        self.departure = legs[0].departure
        self.arrival = legs[-1].arrival


class JourneyPlanner:
    """Finds the best journey between two stops.

    http_get is requests.get on the device. Tests pass a fake one, so they
    never make a real request.
    """

    def __init__(
        self,
        is_connected: Callable[[], bool],
        api_key: str = RESROBOT_API_KEY,
        http_get: Callable[..., Any] = requests.get,
    ):
        self.is_connected = is_connected
        self.api_key = api_key
        self.http_get = http_get

    def find_best_journey(
        self, origin_id: StopID | None, destination_id: StopID | None
    ) -> Journey:
        """Return the journey that arrives first, or raise JourneyError."""
        # Cheap checks first, so no request is made when it cannot succeed
        if origin_id is None or destination_id is None:
            raise JourneyError('Select a start and a destination stop')
        if origin_id == destination_id:
            raise JourneyError('Start and destination are the same stop')
        if not self.api_key:
            raise JourneyError('ResRobot API key missing in secrets.py')
        if not self.is_connected():
            raise JourneyError('No Wi-Fi connection')

        url = TRIP_URL % (origin_id, destination_id, self.api_key)
        response = None
        try:
            response = self.http_get(url, timeout=REQUEST_TIMEOUT_S)
            status = response.status_code
            body = response.text
        except (OSError, ValueError, MemoryError) as error:
            # OSError: no connection, DNS failure or timeout. ValueError: a
            # broken answer. MemoryError: an answer too big for the ESP32.
            # Other errors are bugs and are not hidden. The key is not logged.
            log('journey request failed: %s' % repr(error).replace(self.api_key, '***'))
            raise JourneyError('Could not reach the journey planner')
        finally:
            # Always close, so the ESP32 gets its memory and socket back
            if response is not None:
                response.close()

        try:
            data = json.loads(body)
        except ValueError:  # Not JSON, e.g. an HTML error page
            raise JourneyError('Journey planner error: HTTP %s' % status)
        # ResRobot's own errors come with an errorCode, which
        # parse_best_journey() reports. Any other failed status is shown here.
        if status != 200 and not (isinstance(data, dict) and 'errorCode' in data):
            raise JourneyError('Journey planner error: HTTP %s' % status)
        return parse_best_journey(data)


def parse_best_journey(response: object) -> Journey:
    """Return the alternative that arrives first, or raise JourneyError.

    response is the JSON-decoded answer from ResRobot.
    """
    if not isinstance(response, dict):
        raise JourneyError('Invalid response from journey planner')

    # Only errorCode is shown: errorText can contain the API key
    error_code = response.get('errorCode')
    if error_code == 'SVC_NO_RESULT':
        raise JourneyError('No journey found')
    if error_code is not None:
        raise JourneyError('Journey planner error: %s' % error_code)

    trips = response.get('Trip') or []
    if not trips:
        raise JourneyError('No journey found')

    best = None
    for trip in trips:
        try:
            journey = Journey([JourneyLeg(leg) for leg in trip['LegList']['Leg']])
        except BAD_DATA_ERRORS:
            continue  # Never choose an alternative with missing or invalid data
        if best is None or _is_better(journey, best):
            best = journey

    if best is None:
        raise JourneyError('Could not read journey data')
    return best


def _is_better(a: Journey, b: Journey) -> bool:
    """True if journey a should be shown instead of journey b."""
    if a.arrival != b.arrival:
        return a.arrival < b.arrival  # 1. Earlier arrival wins
    if a.departure != b.departure:
        return a.departure > b.departure  # 2. Later departure wins
    return a.changes < b.changes  # 3. Fewer changes wins


def _read_stop(stop: dict[str, Any]) -> tuple[str, str]:
    """(name, 'YYYY-MM-DD HH:MM') of a leg's Origin or Destination.

    Journeys are ranked by comparing these date/time strings as text, which
    only works if their format is exact, so anything else is rejected.
    """
    name = stop['name']
    if not isinstance(name, str) or not name:
        raise ValueError('missing stop name')
    date = _check_format(stop['date'], '9999-99-99')
    time = _check_format(stop['time'], '99:99:99')
    return name, date + ' ' + time[:5]


def _vehicle_name(leg: dict[str, Any]) -> str:
    """The name of the vehicle on a ride, e.g. its line.

    The docs show 'Product' both as a list and as a single object.
    """
    product = leg.get('Product') or {}
    if isinstance(product, list):
        product = product[0]
    name = product.get('name') or leg.get('name')
    if not isinstance(name, str) or not name:
        raise ValueError('ride without vehicle name')
    return name


def _check_format(text: object, pattern: str) -> str:
    """text if it looks like pattern (9 stands for any digit), else ValueError."""
    if not isinstance(text, str) or len(text) != len(pattern):
        raise ValueError('bad format')
    for char, wanted in zip(text, pattern):
        if not (char.isdigit() if wanted == '9' else char == wanted):
            raise ValueError('bad format')
    return text
