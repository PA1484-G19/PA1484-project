"""Journey screen (US5.2B): search for and pick a start stop and a destination.

The picked stops are saved in self.start and self.destination, so the
journey search (US5.3) can use them.
"""

import lvgl as lv

TYPE_CHECKING = False
if TYPE_CHECKING:
    from data import Data, StopID


def simplify(text: str) -> str:
    """Return text in lowercase with å, ä, ö changed to a, a, o.

    The keyboard has no å, ä, ö, so typing 'grasvik' must still
    find 'Gräsvik'.
    """
    text = text.lower()
    text = text.replace('å', 'a').replace('ä', 'a').replace('ö', 'o')
    # MicroPython's lower() only changes A-Z, so replace the capitals too.
    text = text.replace('Å', 'a').replace('Ä', 'a').replace('Ö', 'o')
    return text


class JourneyScreen:
    """Two search fields (From and To), a list of matching stops and a keyboard."""

    def __init__(self, tile: lv.obj, data: Data):
        self.data = data
        self.start = None  # The picked start stop.
        self.destination = None  # The picked destination stop.
        self.searching = None  # The field the user is typing in right now.

        # Put the widgets under each other.
        tile.set_flex_flow(lv.FLEX_FLOW.COLUMN)
        tile.set_style_pad_all(8, 0)
        tile.set_style_pad_row(8, 0)

        self.from_field = lv.textarea(tile)
        self.from_field.set_one_line(True)
        self.from_field.set_width(lv.pct(100))
        self.from_field.set_placeholder_text('From: tap here and type a stop')
        self.from_field.add_event_cb(self._on_from_clicked, lv.EVENT.CLICKED, None)
        self.from_field.add_event_cb(
            self._on_text_changed, lv.EVENT.VALUE_CHANGED, None
        )

        self.to_field = lv.textarea(tile)
        self.to_field.set_one_line(True)
        self.to_field.set_width(lv.pct(100))
        self.to_field.set_placeholder_text('To: tap here and type a stop')
        self.to_field.add_event_cb(self._on_to_clicked, lv.EVENT.CLICKED, None)
        self.to_field.add_event_cb(self._on_text_changed, lv.EVENT.VALUE_CHANGED, None)

        # The stops that match what the user types.
        self.results = lv.list(tile)
        self.results.set_width(lv.pct(100))
        self.results.set_flex_grow(1)

        self.keyboard = lv.keyboard(tile)

    def _on_from_clicked(self, _event):
        """Tapping From starts a new search for the start stop."""
        if self.searching is not self.from_field:
            self.start = None
            self._start_search(self.from_field)

    def _on_to_clicked(self, _event):
        """Tapping To starts a new search for the destination."""
        if self.searching is not self.to_field:
            self.destination = None
            self._start_search(self.to_field)

    def _start_search(self, field: lv.obj):
        """Empty the field and send the keyboard's letters to it."""
        unfinished = self.searching
        if unfinished is not None:
            unfinished.set_text('')  # The user left the other field without picking.
        self.searching = field
        field.set_text('')
        self.keyboard.set_textarea(field)

    def _on_text_changed(self, _event):
        """Show up to 3 stops whose names contain the typed text."""
        field = self.searching
        if field is None:
            return
        self.results.clean()
        typed = simplify(field.get_text())
        if typed == '':
            return 
        matches = []
        for stop in self.data.get_stops():
            name = self.data.stop_get_name(stop)
            if typed in simplify(name):
                matches.append((name, stop))
        for name, stop in sorted(matches)[:3]:
            self._add_result(name, stop)

    def _add_result(self, name: str, stop: StopID):
        """Add a stop to the list. Tapping it picks that stop."""
        button = self.results.add_button(None, name)
        button.add_event_cb(lambda _event: self._pick(stop), lv.EVENT.CLICKED, None)

    def _pick(self, stop: StopID):
        """Save the tapped stop and show its name in the field."""
        field = self.searching
        if field is None:
            return
        # Stop searching before set_text, so the new text doesn't start a search.
        self.searching = None
        name = self.data.stop_get_name(stop)
        if field is self.from_field:
            self.start = stop
            field.set_text('From: ' + name)
        else:
            self.destination = stop
            field.set_text('To: ' + name)
        self.keyboard.set_textarea(None)
        self.results.clean()