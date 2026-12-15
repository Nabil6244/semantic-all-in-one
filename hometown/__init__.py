"""Hometown Countdown: a card-only style on the Hybrid Map engine for US-state countdown videos
("13 Things You Can't Do on Your Own Land in Indiana", "12 Restaurant Chains That Disappeared").

The Hybrid Map engine (hybrid/, a protected folder) is not changed. Like the optional host (hybrid_host.py), everything is
added from outside it:

  rows.py      the beat CSV's own `countdown` rows (read here, blanked before the Hybrid importer sees the CSV)
  apply.py     after the import: a map pin beat opens every item, then the cards go in as full-screen footage beats
  cards.py     the cards, drawn frame by frame on Food Files' card drawer (foodfiles/cards.py): #N item card, timeline,
               law / document card with a stamp, then-vs-now split, archival photo
  look.py      palette and the 1970s archival photo treatment
  pictures.py  real photos from Wikimedia Commons, through Food Files' Commons code (foodfiles/sources.py)
  render.py    each card drawn to its own short MP4 at Generate (never on a pick or on load)
  prompt.py    the CSV prompt: csv_prompt.txt (here: composition_styles/ is a protected folder) on top of the Hybrid beat prompt

A Hybrid Map CSV without countdown rows is untouched: nothing here runs."""

STYLE_NAME = "Hometown Countdown"
ID_SUFFIX = "_ht"          # every beat this style adds ends with it (a host beat ends with "_host")
