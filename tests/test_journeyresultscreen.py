"""Desktop tests for project/journeyresultscreen.py, with a fake LVGL.

Run from the repository root:
    python -m unittest -v
"""

import json
import sys
import types
import unittest

from tests.helpers import answer, direct, load_project_module, ride, walk


class FakeWidget:
    """Stands in for LVGL objects: remembers a label's text and a list's rows."""

    def __init__(self, _parent: object = None):
        self.text = ''
        self.rows = []

    def set_text(self, text: str):
        self.text = text

    def add_text(self, text: str):
        self.rows.append(text)

    def clean(self):
        self.rows = []

    def align(self, *_args: object):
        pass

    def set_size(self, *_args: object):
        pass


REFRESHES = []
sys.modules['lvgl'] = types.SimpleNamespace(
    obj=FakeWidget,
    label=FakeWidget,
    list=FakeWidget,
    ALIGN=types.SimpleNamespace(TOP_MID=0, BOTTOM_MID=0),
    pct=lambda percent: percent,
    refr_now=REFRESHES.append,
)

jp = load_project_module('journeyplanner')
screens = load_project_module('journeyresultscreen')

ORIGIN = 740032188  # Karlskrona campus Gräsvik
DESTINATION = 740000663  # Lyckeby centrum


def journey_of(*legs: dict) -> object:
    return jp.parse_best_journey(answer(list(legs)))


class TestJourneyDisplay(unittest.TestCase):
    def setUp(self):
        self.screen = screens.JourneyResultScreen(FakeWidget(), None)

    def steps(self, *legs: dict) -> list:
        self.screen.show(journey_of(*legs))
        return self.screen.step_list.rows

    def test_starts_with_a_hint(self):
        self.assertEqual(self.screen.route_label.text, 'Journey')
        self.assertEqual(
            self.screen.step_list.rows, ['Pick a start and a destination stop']
        )

    def test_direct_journey(self):
        steps = self.steps(*direct('10:05', '10:30'))

        self.assertEqual(self.screen.route_label.text, 'Gräsvik -> Lyckeby')
        self.assertEqual(
            self.screen.times_label.text,
            '2026-12-01  Departure 10:05  Arrival 10:30  Changes: 0',
        )
        self.assertEqual(
            steps, ['10:05 - Depart Gräsvik, Bus 1', '10:30 - Arrive at Lyckeby']
        )

    def test_changes_show_the_stop_and_the_next_departure(self):
        steps = self.steps(
            ride('Gräsvik', '10:05', 'B', '10:20', '1'),
            ride('B', '10:22', 'C', '10:40', '6'),
            ride('C', '10:45', 'Lyckeby', '11:00', '9'),
        )

        self.assertEqual(
            steps,
            [
                '10:05 - Depart Gräsvik, Bus 1',
                '10:22 - Change at B, Bus 6',
                '10:45 - Change at C, Bus 9',
                '11:00 - Arrive at Lyckeby',
            ],
        )
        self.assertIn('Changes: 2', self.screen.times_label.text)

    def test_walks_and_transfers(self):
        steps = self.steps(
            walk('Start', '09:55', 'A', '10:00'),
            ride('A', '10:05', 'B', '10:20', '1'),
            walk('B', '10:20', 'C', '10:26'),
            walk('C', '10:26', 'C', '10:28', 'TRSF'),
            ride('C', '10:30', 'End', '10:48', '6'),
        )

        self.assertEqual(
            steps,
            [
                '09:55 - Walk to A',
                '10:05 - Depart A, Bus 1',
                '10:20 - Walk to C',
                '10:26 - Transfer at C',
                '10:30 - Change at C, Bus 6',
                '10:48 - Arrive at End',
            ],
        )
        self.assertIn('Changes: 1', self.screen.times_label.text)

    def test_walk_only_journey(self):
        steps = self.steps(walk('Start', '10:00', 'End', '10:09'))

        self.assertEqual(steps, ['10:00 - Walk to End', '10:09 - Arrive at End'])

    def test_arrival_on_a_later_day_shows_its_date(self):
        night_ride = ride('A', '23:40', 'B', '00:10')
        night_ride['Destination']['date'] = '2026-12-02'
        self.steps(night_ride)

        self.assertIn('Arrival 2026-12-02 00:10', self.screen.times_label.text)


def server(body: dict) -> object:
    """A fake requests.get whose answer is always body."""
    return lambda _url, **_kwargs: types.SimpleNamespace(
        status_code=200, text=json.dumps(body), close=lambda: None
    )


class TestSearching(unittest.TestCase):
    """Uses the real JourneyPlanner with a fake server instead of ResRobot."""

    def test_shows_searching_then_the_journey(self):
        seen_during_request = []

        def http_get(_url: str, timeout: int | None = None) -> object:
            seen_during_request.append((list(screen.step_list.rows), len(REFRESHES)))
            return server(answer(direct('10:05', '10:30')))(_url, timeout=timeout)

        REFRESHES.clear()
        planner = jp.JourneyPlanner(lambda: True, 'test-key', http_get)
        screen = screens.JourneyResultScreen(FakeWidget(), planner)
        screen.show_journey(ORIGIN, DESTINATION)

        # 'Searching' was shown and drawn before the request was made
        self.assertEqual(seen_during_request, [(['Searching for a journey...'], 1)])
        self.assertEqual(screen.step_list.rows[-1], '10:30 - Arrive at Lyckeby')

    def assert_message(
        self,
        message: str,
        wifi: bool = True,
        origin: object = ORIGIN,
        body: dict | None = None,
    ):
        """The message replaces an old journey that was shown before."""
        planner = jp.JourneyPlanner(lambda: wifi, 'test-key', server(body or answer()))
        screen = screens.JourneyResultScreen(FakeWidget(), planner)
        screen.show(journey_of(*direct('10:05', '10:30')))

        screen.show_journey(origin, DESTINATION)

        self.assertEqual(screen.route_label.text, 'Journey')
        self.assertEqual(screen.times_label.text, '')
        self.assertEqual(screen.step_list.rows, [message])

    def test_no_wifi(self):
        self.assert_message('No Wi-Fi connection', wifi=False)

    def test_no_stop_picked(self):
        self.assert_message('Select a start and a destination stop', origin=None)

    def test_no_journey_found(self):
        self.assert_message('No journey found', body={'errorCode': 'SVC_NO_RESULT'})


if __name__ == '__main__':
    unittest.main()
