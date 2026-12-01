"""Sharper stock searches (owner, 2026-12-02): a long clip description becomes 2-5 word queries (subject + setting + place)."""
from providers.stock.query import build_queries, sharp_queries


def test_long_description_becomes_short_sharp_queries():
    q = build_queries("rusted abandoned workshops at a slate quarry in North Wales")
    assert q[0] == "abandoned workshops slate quarry Wales"
    assert q[1] == "rusted abandoned workshops at a slate quarry in North Wales"   # the full text is still tried once
    assert all(2 <= len(x.split()) <= 5 for x in q[:1] + q[2:])


def test_never_one_word_and_place_kept():
    for raw in ("calm quiet lake at the foot of a grey mountain in Snowdonia", "two heavy lorries passing each other in a wide rock tunnel",
                "drone shot of waves crashing on a sea wall in Karachi during a storm"):
        qs = sharp_queries(raw)
        assert qs and all(len(x.split()) >= 2 for x in qs), raw
    assert "Karachi" in sharp_queries("drone shot of waves crashing on a sea wall in Karachi during a storm")[0]
    assert sharp_queries("two heavy lorries passing each other in a wide rock tunnel")[0] == "heavy lorries passing rock tunnel"


def test_short_requests_search_as_before():
    assert build_queries("farmers in a field") == ["farmers in a field", "farmers field", "farmers in a", "farmers"]
    assert build_queries("flooded street") == ["flooded street", "flooded"]
