# -*- coding: utf-8 -*-
"""The Holiday genre pill's logo must sit beside the word, not pinned to the pill edge.

User, 2026-12-08: "the Holiday badge/logo sits near the far left side of its pill, leaving
a noticeably large space before the word Holiday."

Cause: these pills are rendered with use_container_width=True, so the button is as wide as
its column while Streamlit centres the label. A background image pinned at
``background-position: 0.5rem center`` drifts away from the centred word as the column
grows. The asset is not at fault - holiday_logo_64.png has zero transparent padding
(opaque bbox 0,0,64,64), measured 2026-12-08.
"""
from __future__ import annotations

import unittest

from practice_studio import genre_filter_pill_css, genre_pill_label


class TestHolidayPillIconAlignment(unittest.TestCase):
    def setUp(self) -> None:
        self.css = genre_filter_pill_css(genres=["Holiday", "Jazz", "Pop"])

    def test_logo_rides_in_the_label_flow(self) -> None:
        self.assertIn("p::before", self.css)
        self.assertIn("--genre-logo-Holiday", self.css)

    def test_logo_is_not_pinned_to_the_left_edge(self) -> None:
        self.assertNotIn("background-position: 0.5rem center", self.css)

    def test_no_large_left_padding_reserved_for_the_icon(self) -> None:
        self.assertNotIn("padding-left: 2.05rem", self.css)

    def test_icon_keeps_a_small_gap_before_the_word(self) -> None:
        self.assertIn("margin-right: 0.3rem", self.css)

    def test_icon_size_is_unchanged(self) -> None:
        self.assertIn("background-size: 1.2rem 1.2rem", self.css)

    def test_selected_pill_keeps_its_gradient(self) -> None:
        """A CSS gradient IS a background image; the selected state must not lose it."""
        self.assertIn("linear-gradient", self.css)

    def test_artwork_is_preserved_as_a_data_uri(self) -> None:
        self.assertIn("data:image/png;base64", self.css)

    def test_label_still_drops_the_emoji_for_a_logo_genre(self) -> None:
        """Filter behaviour and labelling are unchanged - only placement moved."""
        self.assertEqual(genre_pill_label("Holiday"), "Holiday")

    def test_every_before_selector_targets_the_pseudo_element(self) -> None:
        """Regression: the ::before declarations must never reach a bare button.

        `_btn_sel` returns a COMMA-SEPARATED list of four selectors. Appending
        " p::before" to the whole string attached the pseudo-element to the LAST
        selector only; the other three received the declarations themselves and
        `width: 1.2rem` collapsed the real Holiday pill from 416px to ~19px, with the
        label wrapping one letter per line. Measured on the test VM, 2026-12-08.
        """
        import re

        m = re.search(
            r"((?:[^{}]*p::before[^{}]*,\s*)*[^{}]*p::before)\s*\{", self.css
        )
        self.assertIsNotNone(m, "no ::before rule found in the generated CSS")
        parts = [x.strip() for x in m.group(1).split(",")]
        self.assertGreater(len(parts), 1)
        bad = [x for x in parts if not x.endswith("p::before")]
        self.assertEqual(bad, [], f"{len(bad)} selector(s) would style the button itself")

    def test_emoji_genres_are_untouched(self) -> None:
        self.assertNotIn("--genre-logo-Jazz", self.css)
        self.assertNotIn("--genre-logo-Pop", self.css)


if __name__ == "__main__":
    unittest.main()
