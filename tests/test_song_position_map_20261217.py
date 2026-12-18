import unittest
from song_position_map import build_position_map, locate, section_label


class PositionMap(unittest.TestCase):
    TOK = ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5|G7", "Cm7", "Cm7:3|G7:1", "Cm7"]
    SEC = ["A", "A", "A", "A", "B", "B", "A", "A"]

    def _m(self, **kw):
        return build_position_map(self.TOK, self.SEC, bar_sec=2.0, beats_per_bar=4, count_in_sec=kw.pop("ci", 2.0), **kw)

    def test_bar_beat_chord_follow_the_clock(self):
        m = self._m()
        self.assertEqual(locate(m, 1.0)["state"], "count-in")
        p = locate(m, 2.0 + 4 * 2.0 + 1.1)            # bar 5, second half: the second chord of Dm7b5|G7
        self.assertEqual((p["bar"], p["beat"], p["chord"]), (5, 3, "G7"))
        p = locate(m, 2.0 + 4 * 2.0 + 0.4)
        self.assertEqual((p["bar"], p["beat"], p["chord"]), (5, 1, "Dm7b5"))

    def test_weighted_change_inside_a_bar(self):
        m = self._m()
        p = locate(m, 2.0 + 6 * 2.0 + 1.6)             # beat 4 of bar 7: G7 after three beats of Cm7
        self.assertEqual((p["bar"], p["chord"]), (7, "G7"))
        p = locate(m, 2.0 + 6 * 2.0 + 1.0)
        self.assertEqual(p["chord"], "Cm7")

    def test_a_label_that_returns_is_a_repeat_identical_chords_are_not(self):
        m = self._m()
        labels = [section_label(s) for s in m["sections"]]
        self.assertEqual(labels, ["A (1 of 2)", "B", "A (2 of 2)"])
        # bars 2.. of A share chords with bar 7 but only the label decides: B is not "a repeat of anything"
        self.assertNotIn("of", section_label(m["sections"][1]))

    def test_next_section_and_passes(self):
        m = self._m(loops=2)
        p = locate(m, 2.0 + 1 * 2.0 + 0.1)
        self.assertEqual(p["next"], {"name": "B", "bar": 5})
        self.assertEqual(p["pass"], 1)
        p2 = locate(m, 2.0 + 8 * 2.0 + 0.1)
        self.assertEqual((p2["pass"], p2["bar"]), (2, 1))
        self.assertEqual(locate(m, 2.0 + 16 * 2.0 + 1)["state"], "end")


if __name__ == "__main__":
    unittest.main()
