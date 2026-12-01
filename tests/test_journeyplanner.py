"""Desktop tests for project/journeyplanner.py (no ESP32, LVGL or network).

Run from the repository root:
    python -m unittest -v
"""

import json
import typing
import unittest

from tests.helpers import LOG_LINES, answer, at, direct, load_project_module, ride, walk

jp = load_project_module('journeyplanner')


class TestJourneys(unittest.TestCase):
    def test_direct_journey(self):
        journey = jp.parse_best_journey(answer(direct('10:05', '10:30')))

        self.assertEqual(journey.changes, 0)
        self.assertEqual(journey.legs[0].from_stop, 'Gräsvik')
        self.assertEqual(journey.legs[-1].to_stop, 'Lyckeby')
        self.assertEqual(journey.departure, at('10:05'))
        self.assertEqual(journey.arrival, at('10:30'))
        self.assertEqual(journey.rides[0].line, 'Bus 1')
        self.assertEqual(journey.rides[1:], [])

    def test_transfers_keep_each_change_stop_and_departure_time(self):
        journey = jp.parse_best_journey(
            answer(
                [
                    ride('Gräsvik', '10:05', 'B', '10:20', '1'),
                    ride('B', '10:22', 'C', '10:40', '6'),
                    ride('C', '10:45', 'Lyckeby', '11:00', '9'),
                ]
            )
        )

        self.assertEqual(journey.changes, 2)
        self.assertEqual(
            [(leg.from_stop, leg.departure, leg.line) for leg in journey.rides[1:]],
            [('B', at('10:22'), 'Bus 6'), ('C', at('10:45'), 'Bus 9')],
        )
        self.assertEqual(journey.arrival, at('11:00'))

    def test_walks_and_transfers_are_not_changes(self):
        journey = jp.parse_best_journey(
            answer(
                [
                    walk('Start', '09:55', 'A', '10:00'),
                    ride('A', '10:05', 'B', '10:20', '1'),
                    walk('B', '10:20', 'C', '10:26'),
                    walk('C', '10:26', 'C', '10:28', 'TRSF'),
                    ride('C', '10:30', 'D', '10:40', '6'),
                    walk('D', '10:40', 'End', '10:48'),
                ]
            )
        )

        self.assertEqual(
            [leg.kind for leg in journey.legs],
            ['WALK', 'JNY', 'WALK', 'TRSF', 'JNY', 'WALK'],
        )
        self.assertEqual(journey.changes, 1)
        # The change stop is where the next ride starts, after the walk
        self.assertEqual(journey.rides[1].from_stop, 'C')
        self.assertEqual(journey.rides[1].departure, at('10:30'))
        # The journey starts and ends with the walks
        self.assertEqual(journey.departure, at('09:55'))
        self.assertEqual(journey.arrival, at('10:48'))
        self.assertEqual(journey.legs[0].line, '')

    def test_product_as_single_object(self):
        leg = ride('A', '10:00', 'B', '10:20', '6')
        leg['Product'] = leg['Product'][0]

        self.assertEqual(jp.parse_best_journey(answer([leg])).rides[0].line, 'Bus 6')


class TestRanking(unittest.TestCase):
    def best_line(self, *trips: list) -> str:
        return jp.parse_best_journey(answer(*trips)).rides[0].line

    def test_earliest_arrival_wins_even_when_not_first(self):
        self.assertEqual(
            self.best_line(
                direct('10:00', '11:00', 'slow'),
                direct('10:10', '10:48', 'fast'),
                direct('10:20', '10:55', 'late'),
            ),
            'Bus fast',
        )

    def test_same_arrival_prefers_later_departure(self):
        self.assertEqual(
            self.best_line(
                direct('10:00', '10:48', 'early'), direct('10:15', '10:48', 'late')
            ),
            'Bus late',
        )

    def test_same_arrival_and_departure_prefers_fewer_changes(self):
        two_changes = [
            ride('A', '10:00', 'B', '10:10', 'many'),
            ride('B', '10:12', 'C', '10:30'),
            ride('C', '10:35', 'D', '10:48'),
        ]
        one_change = [
            ride('A', '10:00', 'B', '10:10', 'few'),
            ride('B', '10:15', 'D', '10:48'),
        ]

        self.assertEqual(self.best_line(two_changes, one_change), 'Bus few')

    def test_date_counts_not_only_the_clock(self):
        # 00:10 tomorrow is later than 23:59 today
        after_midnight = ride('A', '23:40', 'B', '00:10', 'tomorrow')
        after_midnight['Destination']['date'] = '2026-12-02'

        self.assertEqual(
            self.best_line(
                [after_midnight], [ride('A', '23:45', 'B', '23:59', 'today')]
            ),
            'Bus today',
        )


def broken_trips() -> dict:
    """Trips that each break one rule. All arrive at 10:20, before the valid
    trip in the test, so a missed check would make the broken one win."""

    def changed(change: typing.Callable[[dict], object]) -> list:
        leg = ride('A', '10:00', 'B', '10:20', 'broken')
        change(leg)
        return [leg]

    return {
        'missing time': changed(lambda leg: leg['Origin'].pop('time')),
        'time format': changed(lambda leg: leg['Destination'].update(time='9:5:00')),
        'time without seconds': changed(
            lambda x: x['Destination'].update(time='10:20')
        ),
        'date format': changed(
            lambda leg: leg['Destination'].update(date='01/12/2026')
        ),
        'missing stop name': changed(lambda leg: leg['Origin'].pop('name')),
        'empty stop name': changed(lambda leg: leg['Origin'].update(name='')),
        'unknown leg type': changed(lambda leg: leg.update(type='BIKE')),
        'ride without vehicle': changed(lambda leg: leg.update(Product=[], name='')),
        'leg is not an object': [None],
        'no legs': [],
    }


class TestErrorsAndInvalidData(unittest.TestCase):
    def assert_error(self, response: object, message: str):
        with self.assertRaises(jp.JourneyError) as caught:
            jp.parse_best_journey(response)
        self.assertEqual(str(caught.exception), message)

    def test_no_journey_found(self):
        for response in (answer(), {}, {'errorCode': 'SVC_NO_RESULT'}):
            with self.subTest(response=response):
                self.assert_error(response, 'No journey found')

    def test_other_error_code_is_shown(self):
        self.assert_error({'errorCode': 'SVC_LOC'}, 'Journey planner error: SVC_LOC')

    def test_response_that_is_not_an_object(self):
        self.assert_error(
            ['not', 'an', 'object'], 'Invalid response from journey planner'
        )

    def test_invalid_alternative_is_never_chosen(self):
        valid = direct('10:00', '10:45', 'valid')
        for description, broken in broken_trips().items():
            with self.subTest(description):
                self.assertEqual(
                    jp.parse_best_journey(answer(broken, valid)).rides[0].line,
                    'Bus valid',
                )
                self.assert_error(answer(broken), 'Could not read journey data')


TEST_KEY = 'test-key-123'  # Not a real key
ORIGIN = 740032188  # Karlskrona campus Gräsvik
DESTINATION = 740000663  # Lyckeby centrum


class FakeResponse:
    """Looks like a requests response: status_code, text and close()."""

    def __init__(self, status_code: int, text: str, fail_on_read: bool = False):
        self.status_code = status_code
        self._text = text
        self.fail_on_read = fail_on_read
        self.closed = False

    @property
    def text(self) -> str:
        if self.fail_on_read:
            raise OSError('connection reset while reading')
        return self._text

    def close(self):
        self.closed = True


class FakeHttp:
    """Stands in for requests.get: records each call, then returns the
    prepared response or raises the prepared error."""

    def __init__(self, result: FakeResponse | Exception):
        self.result = result
        self.calls = []

    def __call__(self, url: str, timeout: int | None = None) -> FakeResponse:
        self.calls.append((url, timeout))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def reply(status: int, body: object) -> FakeHttp:
    """A fake server answering with status and body (JSON unless a str)."""
    text = body if isinstance(body, str) else json.dumps(body)
    return FakeHttp(FakeResponse(status, text))


class TestJourneyPlanner(unittest.TestCase):
    def setUp(self):
        LOG_LINES.clear()

    def assert_search_error(
        self,
        http: FakeHttp,
        message: str,
        origin: object = ORIGIN,
        key: str = TEST_KEY,
        wifi: bool = True,
    ):
        planner = jp.JourneyPlanner(lambda: wifi, key, http)
        with self.assertRaises(jp.JourneyError) as caught:
            planner.find_best_journey(origin, DESTINATION)
        self.assertEqual(str(caught.exception), message)

    def test_successful_search(self):
        http = reply(
            200, answer(direct('10:00', '11:00', 'slow'), direct('10:10', '10:48'))
        )
        planner = jp.JourneyPlanner(lambda: True, TEST_KEY, http)

        self.assertEqual(
            planner.find_best_journey(ORIGIN, DESTINATION).arrival, at('10:48')
        )
        url, timeout = http.calls[0]
        self.assertEqual(
            url,
            'https://api.resrobot.se/v2.1/trip?format=json&originId=740032188'
            '&destId=740000663&numF=5&passlist=0&accessId=' + TEST_KEY,
        )
        self.assertEqual(timeout, jp.REQUEST_TIMEOUT_S)
        self.assertTrue(http.result.closed)

    def test_no_request_when_it_cannot_succeed(self):
        http = reply(200, answer(direct('10:00', '10:20')))
        no_stop = 'Select a start and a destination stop'
        same_stop = 'Start and destination are the same stop'
        no_key = 'ResRobot API key missing in secrets.py'

        self.assert_search_error(http, no_stop, origin=None)
        self.assert_search_error(http, same_stop, origin=DESTINATION)
        self.assert_search_error(http, no_key, key='')
        self.assert_search_error(http, 'No Wi-Fi connection', wifi=False)
        self.assertEqual(http.calls, [])

    def test_connection_failure_is_logged_without_the_key(self):
        error = OSError('failed: /v2.1/trip?accessId=%s' % TEST_KEY)

        self.assert_search_error(FakeHttp(error), 'Could not reach the journey planner')
        self.assertNotIn(TEST_KEY, LOG_LINES[-1])
        self.assertIn('***', LOG_LINES[-1])

    def test_failure_while_reading_still_closes_response(self):
        http = FakeHttp(FakeResponse(200, '', fail_on_read=True))

        self.assert_search_error(http, 'Could not reach the journey planner')
        self.assertTrue(http.result.closed)

    def test_programming_errors_are_not_hidden(self):
        # Only network errors become a message; a bug must stay visible
        planner = jp.JourneyPlanner(lambda: True, TEST_KEY, FakeHttp(TypeError('bug')))
        with self.assertRaises(TypeError):
            planner.find_best_journey(ORIGIN, DESTINATION)

    def test_error_page_that_is_not_json(self):
        http = reply(503, '<html>Service Unavailable</html>')

        self.assert_search_error(http, 'Journey planner error: HTTP 503')
        self.assertTrue(http.result.closed)

    def test_failed_status_with_json_but_no_error_code(self):
        http = reply(500, {'message': 'Internal error'})

        self.assert_search_error(http, 'Journey planner error: HTTP 500')

    def test_rejected_key_is_not_shown(self):
        # The real ResRobot answer to a rejected key: status 401, and
        # errorText contains the key itself
        http = reply(
            401,
            {
                'serverVersion': '2.45.1',
                'errorCode': 'API_AUTH',
                'errorText': 'access denied for %s on tripSearch' % TEST_KEY,
            },
        )

        self.assert_search_error(http, 'Journey planner error: API_AUTH')
        self.assertEqual(LOG_LINES, [])


if __name__ == '__main__':
    unittest.main()
