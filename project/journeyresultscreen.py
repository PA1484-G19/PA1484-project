"""Shows the journey that arrives first between two stops (US5.3B).

This screen does not pick the stops: the journey selection screen (US5.2B)
calls show_journey() with the IDs of the two picked stops.
"""

import lvgl as lv
from journeyplanner import Journey, JourneyError, JourneyPlanner

TYPE_CHECKING = False
if TYPE_CHECKING:
    from data import StopID


class JourneyResultScreen:
    def __init__(self, tile: lv.obj, planner: JourneyPlanner):
        self.planner = planner

        self.route_label = lv.label(tile)
        self.route_label.align(lv.ALIGN.TOP_MID, 0, 20)

        self.times_label = lv.label(tile)
        self.times_label.align(lv.ALIGN.TOP_MID, 0, 45)

        self.step_list = lv.list(tile)
        self.step_list.set_size(lv.pct(100), lv.pct(75))
        self.step_list.align(lv.ALIGN.BOTTOM_MID, 0, 0)

        self.show_message('Pick a start and a destination stop')

    def show_journey(self, origin_id: StopID | None, destination_id: StopID | None):
        """Search for the best journey between two stops and show it."""
        self.show_message('Searching for a journey...')
        # The search waits for ResRobot, so draw the message before it starts
        lv.refr_now(None)
        try:
            journey = self.planner.find_best_journey(origin_id, destination_id)
        except JourneyError as error:
            self.show_message(str(error))
            return
        self.show(journey)

    def show(self, journey: Journey):
        start = journey.legs[0].from_stop
        destination = journey.legs[-1].to_stop
        self.route_label.set_text('%s -> %s' % (start, destination))
        self.times_label.set_text(summary(journey))
        self.step_list.clean()
        for step in journey_steps(journey):
            self.step_list.add_text(step)

    def show_message(self, message: str):
        """Show a message instead of a journey, for example an error."""
        self.route_label.set_text('Journey')
        self.times_label.set_text('')
        self.step_list.clean()
        self.step_list.add_text(message)


def summary(journey: Journey) -> str:
    """E.g. '2026-12-01  Departure 10:05  Arrival 10:48  Changes: 1'."""
    date = journey.departure[:10]
    arrival = _clock(journey.arrival)
    if journey.arrival[:10] != date:
        arrival = journey.arrival  # Arrives on a later day, so show the date
    return '%s  Departure %s  Arrival %s  Changes: %d' % (
        date,
        _clock(journey.departure),
        arrival,
        journey.changes,
    )


def journey_steps(journey: Journey) -> list[str]:
    """One line per step, e.g. '10:22 - Change at Stop B, Bus 6'."""
    steps = []
    for leg in journey.legs:
        time = _clock(leg.departure)
        if leg.kind == 'WALK':
            steps.append('%s - Walk to %s' % (time, leg.to_stop))
        elif leg.kind == 'TRSF':
            steps.append('%s - Transfer at %s' % (time, leg.from_stop))
        elif leg is journey.rides[0]:
            steps.append('%s - Depart %s, %s' % (time, leg.from_stop, leg.line))
        else:  # Every later ride starts where the user changes vehicle
            steps.append('%s - Change at %s, %s' % (time, leg.from_stop, leg.line))
    end = journey.legs[-1].to_stop
    steps.append('%s - Arrive at %s' % (_clock(journey.arrival), end))
    return steps


def _clock(date_time: str) -> str:
    """'HH:MM' from 'YYYY-MM-DD HH:MM'."""
    return date_time[11:]
