"""What video 4 films on the dashboard's own page: its Rig reference, in a quiet cockpit.

The session is the invented one of ../dashboard/session.py: nobody's player, ship or place. A step's `do` is a function
do_<name>(film, seconds, more) here; `film` is kit/page.py's Film.
"""
from page import session

OTHER = session("dashboard")


def cockpit(film):
    """A small ship that has left New Babbage; nothing goes on."""
    film.open(OTHER.past(1500, OTHER.PISCES, left=False))
    film.ship(OTHER.PISCES, speed=18.0, fuel=0.79)


SETS = {"cockpit": cockpit}


LEFT = [0, 92, 1236, 582]                    # the drawing and its list: near enough to read


def tab(name):
    return '.rig .tab[data-page="%s"]' % name


def do_pick_a_mode(film, seconds, more):
    """Opens the Rig reference and presses one of its modes. `with`: the mode."""
    film.look()
    film.over(1.6)
    film.click("#sw-rig", 1.0, "!!document.querySelector('.rig .rr')")
    film.over(0.8)
    film.click('.rig .mode[data-mode="%s"]' % more, 1.0, "document.querySelector('.rig').dataset.mode === '%s'" % more)
    film.over(0.5)
    film.look(LEFT)
    film.over(1.6)
    film.click(tab("grip_side"), 0.9, "document.querySelector('.rig .tab[data-page=\"grip_side\"]').getAttribute('aria-selected') === 'true'")
    film.over(seconds - film.since())


def do_find_it(film, seconds, more):
    """Find, a word, and its button on the drawing. `with`: the word."""
    film.click(tab("find"), 0.5, "!!document.querySelector('.rig .find__in')")
    film.click(".rig .find__in", 0.5)
    film.type(more)
    film.over(0.3)
    film.click('.rig .rr[data-key="js2-1"]', 0.6, "window.scdash.rig().state.page === 'keypad'")
    film.over(max(2.0, seconds - film.since()))
