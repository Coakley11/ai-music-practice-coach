"""New song must be a new song: its own Original Key, its own title, its own identity.

The user's phone report (2026-12-03): working song Blues in F minor, press New song, the
editor still said "Editing <the previous song>", the Original Key still read F minor, and
choosing C major would not stick.

Two defects were reproduced behind that, both in custom_progression_lab:

* a Streamlit selectbox that is still mounted from the previous song republishes its value
  into session_state, and the widget owner id had ALREADY been advanced to the new draft by
  apply_cpl_session_progression - so an id comparison called the stale value "ours" and
  committed the previous song's Original Key onto the brand-new draft;
* ``_REMOUNT_ORIGINAL_KEYS`` treats C as an untrustworthy remount placeholder, so an
  explicit choice of C was discarded and the previous key reinstated. Measured before the
  fix: from an Fm draft, D/G/Am/Cm all committed and C alone reverted to Fm.

These are state-level tests. The real Streamlit interaction path is covered separately by a
browser round; nothing here claims browser behaviour.
"""

from __future__ import annotations

import unittest

from custom_progression_lab import (
    CPL_ACTIVE_KEY,
    CPL_ADDED_PROGRESSION_STYLES,
    CPL_COMMIT_OWNER_ID_KEY,
    CPL_LEGACY_PROGRESSION_STYLES,
    CPL_ORIGINAL_KEY_WIDGET_STAMP,
    CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE,
    CPL_PROGRESSION_STYLES,
    CPL_TITLE_COMMIT,
    CPL_WIDGET_OWNER_ID_KEY,
    PENDING_CPL_ORIGINAL_KEY,
    PENDING_CPL_TITLE,
    apply_cpl_session_progression,
    apply_pending_custom_original_key,
    commit_user_original_key,
    cpl_draft_written_key,
    cpl_original_key_heal_is_blocked,
    cpl_style_audio_support,
    cpl_user_chose_original_key,
    default_active_progression,
    save_progression,
    set_original_key_center,
    start_new_progression,
)
from songs.music_source import mark_cpl_intentional_new_song, snapshot_last_custom_state


def blues_in_f_minor() -> dict:
    active = default_active_progression()
    active["id"] = "blues-fm-1"
    active["name"] = "Blues in F minor"
    active["progression_style"] = "Blues"
    active["original_sections"] = {
        "Verse": [
            {"chord": "Fm", "bars": 1},
            {"chord": "Bbm", "bars": 1},
            {"chord": "Cm", "bars": 1},
            {"chord": "Fm", "bars": 1},
        ]
    }
    active["user_locked_home_key"] = True
    return set_original_key_center(active, "Fm")


def working_on_blues() -> tuple[dict, dict]:
    """A session with Blues in F minor as the working Custom song."""
    session: dict = {}
    blues = blues_in_f_minor()
    apply_cpl_session_progression(session, blues)
    snapshot_last_custom_state(session)
    return session, blues


def press_new_song(session: dict) -> str:
    """What cpl_on_new_song_callback does, without Streamlit. Returns the new draft id."""
    mark_cpl_intentional_new_song(session)
    apply_cpl_session_progression(session, start_new_progression(), reset_display_key=True)
    return str((session.get(CPL_ACTIVE_KEY) or {}).get("id") or "")


def choose_original_key(session: dict, token: str) -> dict:
    """The musician choosing a key in the selectbox, which was already mounted."""
    session[CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE] = True
    session["cpl_original_key"] = token
    return commit_user_original_key(
        session, token, active=session.get(CPL_ACTIVE_KEY), source="user_widget"
    )


class TestTheReportedRegression(unittest.TestCase):
    """Blues in F minor -> New song -> C major -> Save -> Reopen."""

    def test_c_major_survives_save_and_reopen(self) -> None:
        session, blues = working_on_blues()
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm")

        new_id = press_new_song(session)
        self.assertTrue(new_id)
        self.assertNotEqual(new_id, "blues-fm-1")

        choose_original_key(session, "C")
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C",
            "an explicit C major must stick - before the fix this reverted to Fm",
        )

        draft = dict(session[CPL_ACTIVE_KEY])
        draft["name"] = "Brand New Song"
        store: dict = {}
        save_progression(store, "Brand New Song", draft)
        self.assertIn("Brand New Song", store)
        self.assertEqual(
            str(store["Brand New Song"].get("original_key_center") or ""), "C",
            "the saved record must carry C, not the previous song's key",
        )

        reopened: dict = {}
        apply_cpl_session_progression(reopened, dict(store["Brand New Song"]))
        self.assertEqual(
            cpl_draft_written_key(reopened[CPL_ACTIVE_KEY]), "C",
            "reopening must bring back C major",
        )

    def test_blues_in_f_minor_is_untouched(self) -> None:
        """The previous song must survive the new one being created and re-keyed.

        Asserted against the saved library record, because that is what "Blues in F minor
        must remain unchanged" means to the musician. The exact chord spellings are
        captured rather than hard-coded: set_original_key_center TRANSPOSES the stored
        sections into the key it is given, so writing Fm chords and then declaring the key
        Fm moves them - that is authoring, not a defect, and it is not what this test is
        about.
        """
        session, blues = working_on_blues()
        store: dict = {}
        save_progression(store, "Blues in F minor", dict(blues))
        before_chords = [c["chord"] for c in store["Blues in F minor"]["original_sections"]["Verse"]]
        before_key = str(store["Blues in F minor"].get("original_key_center") or "")
        self.assertEqual(before_key, "Fm")

        press_new_song(session)
        choose_original_key(session, "C")

        record = store["Blues in F minor"]
        self.assertEqual(record.get("name"), "Blues in F minor")
        self.assertEqual(str(record.get("original_key_center") or ""), "Fm")
        self.assertEqual(
            [c["chord"] for c in record["original_sections"]["Verse"]], before_chords,
            "creating and re-keying a new song must not rewrite the saved chart",
        )
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C",
            "and the new song is the one that holds C",
        )


class TestNothingLeaksIntoTheNewDraft(unittest.TestCase):
    def test_the_previous_title_does_not_carry_over(self) -> None:
        session, _blues = working_on_blues()
        self.assertEqual(session.get(CPL_TITLE_COMMIT), "Blues in F minor")
        press_new_song(session)
        live = session[CPL_ACTIVE_KEY]
        self.assertNotIn("Blues", str(live.get("name") or ""))
        self.assertIsNone(session.get(CPL_TITLE_COMMIT))
        self.assertIsNone(session.get(PENDING_CPL_TITLE))

    def test_the_previous_original_key_does_not_carry_over(self) -> None:
        session, _blues = working_on_blues()
        press_new_song(session)
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C")
        self.assertIsNone(session.get(PENDING_CPL_ORIGINAL_KEY))

    def test_a_stale_widget_value_cannot_overwrite_the_new_draft(self) -> None:
        """The core defect: a still-mounted selectbox republishing the old song's key.

        All three owner-id states are covered because the old guard passed two of them -
        it only rejected the stale value while the stamp still named the song being left.
        """
        for owner in ("cleared", "previous song", "new draft"):
            with self.subTest(widget_owner=owner):
                session, _blues = working_on_blues()
                new_id = press_new_song(session)

                session["cpl_original_key"] = "Fm"  # Streamlit republishes it
                if owner == "cleared":
                    session.pop(CPL_WIDGET_OWNER_ID_KEY, None)
                elif owner == "previous song":
                    session[CPL_WIDGET_OWNER_ID_KEY] = "blues-fm-1"
                else:
                    session[CPL_WIDGET_OWNER_ID_KEY] = new_id

                apply_pending_custom_original_key(session, session.get(CPL_ACTIVE_KEY))
                self.assertEqual(
                    cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C",
                    "the stale Fm must not be adopted by the new draft",
                )
                choose_original_key(session, "C")
                self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C")

    def test_consecutive_new_songs_each_start_clean(self) -> None:
        session, _blues = working_on_blues()
        seen: set[str] = set()
        for n in range(3):
            new_id = press_new_song(session)
            self.assertNotIn(new_id, seen, "each New song needs its own identity")
            seen.add(new_id)
            self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C")
            self.assertNotIn("Blues", str(session[CPL_ACTIVE_KEY].get("name") or ""))
            choose_original_key(session, "D" if n % 2 else "Am")
            self.assertEqual(
                cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "D" if n % 2 else "Am"
            )


class TestGenuineRemountsAreStillProtected(unittest.TestCase):
    """The old guard existed for a real reason; widening it must not remove that."""

    def _fm_draft(self):
        active = default_active_progression()
        active["id"] = "song-1"
        active["user_locked_home_key"] = True
        active = set_original_key_center(active, "Fm")
        return {CPL_ACTIVE_KEY: active, CPL_COMMIT_OWNER_ID_KEY: "song-1"}, active

    def test_a_fresh_mount_publishing_default_c_is_refused(self) -> None:
        session, active = self._fm_draft()
        session[CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE] = False
        commit_user_original_key(session, "C", active=active, source="widget")
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm",
            "a mount artefact must not wipe the stored key",
        )

    def test_hydration_replaying_a_token_is_refused(self) -> None:
        session, active = self._fm_draft()
        commit_user_original_key(session, "C", active=active, source="pending")
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm")

    def test_an_explicit_choice_of_c_is_honoured(self) -> None:
        for source in ("user_widget", "chip"):
            with self.subTest(source=source):
                session, active = self._fm_draft()
                session[CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE] = True
                commit_user_original_key(session, "C", active=active, source=source)
                self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "C")

    def test_every_major_and_minor_choice_commits(self) -> None:
        for target in ("C", "D", "Eb", "G", "A", "Bb", "F#", "Am", "Cm", "Fm", "Bm"):
            with self.subTest(key=target):
                session, active = self._fm_draft()
                choose_original_key(session, target)
                self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), target)


class TestNewSongDoesNotChangeTheActiveSong(unittest.TestCase):
    """New song edits the draft. Only Set as Active Song may move the global source."""

    ACTIVE_KEYS = (
        "active_music_source",
        "active_catalog_pick_key",
        "selected_song",
        "studio_page",
    )

    def test_the_global_active_song_is_left_alone(self) -> None:
        session, _blues = working_on_blues()
        session["active_music_source"] = "catalog"
        session["active_catalog_pick_key"] = "Pop\x1fSome Catalog Song"
        session["selected_song"] = {"title": "Some Catalog Song", "key": "G"}
        session["studio_page"] = "custom"
        before = {k: session.get(k) for k in self.ACTIVE_KEYS}

        press_new_song(session)
        choose_original_key(session, "C")

        after = {k: session.get(k) for k in self.ACTIVE_KEYS}
        self.assertEqual(
            before, after,
            "pressing New song must not promote the draft to the Active Song",
        )


class TestStyleSelector(unittest.TestCase):
    """The styles a Custom song may be saved as, and what they really sound like."""

    def test_latin_jazz_and_samba_are_offered(self) -> None:
        self.assertIn("Latin jazz", CPL_PROGRESSION_STYLES)
        self.assertIn("Samba", CPL_PROGRESSION_STYLES)

    def test_the_original_styles_are_all_still_offered(self) -> None:
        """Backward compatibility: a saved chart's style must still be selectable."""
        for style in CPL_LEGACY_PROGRESSION_STYLES:
            with self.subTest(style=style):
                self.assertIn(style, CPL_PROGRESSION_STYLES)

    def test_the_added_styles_are_all_offered(self) -> None:
        for style in CPL_ADDED_PROGRESSION_STYLES:
            with self.subTest(style=style):
                self.assertIn(style, CPL_PROGRESSION_STYLES)

    def test_no_duplicates(self) -> None:
        self.assertEqual(len(CPL_PROGRESSION_STYLES), len(set(CPL_PROGRESSION_STYLES)))

    def test_a_chosen_style_survives_save_and_reopen(self) -> None:
        for style in ("Latin jazz", "Samba", "Blues", "Rock"):
            with self.subTest(style=style):
                session, _blues = working_on_blues()
                press_new_song(session)
                choose_original_key(session, "C")
                draft = dict(session[CPL_ACTIVE_KEY])
                draft["name"] = f"Song in {style}"
                draft["progression_style"] = style
                store: dict = {}
                save_progression(store, draft["name"], draft)
                self.assertEqual(store[draft["name"]].get("progression_style"), style)

                reopened: dict = {}
                apply_cpl_session_progression(reopened, dict(store[draft["name"]]))
                self.assertEqual(
                    reopened[CPL_ACTIVE_KEY].get("progression_style"), style,
                    "the chosen style must come back exactly as chosen",
                )
                self.assertEqual(cpl_draft_written_key(reopened[CPL_ACTIVE_KEY]), "C")

    def test_audio_support_is_reported_not_hidden(self) -> None:
        """A style whose own groove is switched off must say so and keep the style."""
        own, groove, note = cpl_style_audio_support("Latin jazz")
        if own:
            # MUSIC_LATIN_GROOVES is on in this environment: its own groove plays.
            self.assertEqual(groove, "Latin jazz")
            self.assertEqual(note, "")
        else:
            self.assertEqual(groove, "Bossa nova")
            self.assertIn("Latin jazz", note)
            self.assertIn("Bossa nova", note)
            self.assertTrue(note.endswith("."), "the note must read as a sentence")

    def test_a_legacy_alias_is_not_called_a_substitution(self) -> None:
        """"Bossa" resolving to "Bossa nova" is the same groove under its own name."""
        for style in ("Bossa", "Jazz", "Pop", "Rock", "Blues", "Funk", "Soul/R&B"):
            with self.subTest(style=style):
                own, _groove, note = cpl_style_audio_support(style)
                self.assertTrue(own, f"{style} names its own groove")
                self.assertEqual(note, "")

    def test_styles_with_implemented_grooves_claim_no_substitution(self) -> None:
        """The reporter must not invent a substitution for a groove that really exists.

        These styles are deliberately NOT offered in the Custom selector - adding them would
        be a separate feature - but the app does implement their grooves, so if one is ever
        offered or arrives on a saved chart it must not be reported as substituted.
        """
        for style in ("Ballad", "Jewish groove", "Jewish hora", "Klezmer groove", "Jewish ballad"):
            self.assertNotIn(style, CPL_PROGRESSION_STYLES)
            with self.subTest(style=style):
                own, groove, note = cpl_style_audio_support(style)
                self.assertTrue(own)
                self.assertEqual(groove, style)
                self.assertEqual(note, "")


class TestEveryAdopterOfTheWidgetValue(unittest.TestCase):
    """The leak the first version of this suite missed entirely.

    Fixing the pre-mount hook (apply_pending_custom_original_key) made these tests green
    while the real page still inherited the previous key, because cpl_page_ui calls
    sync_cpl_draft_widgets_to_active immediately AFTER the selectbox renders and that
    copies cpl_original_key into the draft again. A browser round caught it; unit tests
    that only exercised the hook could not. Every adopter of the widget value needs the
    same ownership test, so each one gets a test here.
    """

    def test_the_syncer_does_not_adopt_the_previous_songs_key(self) -> None:
        from custom_progression_lab import sync_cpl_draft_widgets_to_active

        session, _blues = working_on_blues()
        new_id = press_new_song(session)
        session["cpl_original_key"] = "Fm"  # still mounted from Blues
        session[CPL_WIDGET_OWNER_ID_KEY] = new_id  # already advanced - the old guard's hole

        active = sync_cpl_draft_widgets_to_active(session, session.get(CPL_ACTIVE_KEY))
        session[CPL_ACTIVE_KEY] = active
        self.assertEqual(
            cpl_draft_written_key(active), "C",
            "the syncer must not copy the previous song's Original Key into a new draft",
        )
        self.assertTrue(
            session.get("_cpl_reseed_widgets_from_active"),
            "it should ask the page to re-seed the selectbox from the draft",
        )

    def test_the_syncer_does_adopt_a_value_chosen_for_this_draft(self) -> None:
        """It must still do its job when the value really is this draft's."""
        from custom_progression_lab import sync_cpl_draft_widgets_to_active

        session, _blues = working_on_blues()
        press_new_song(session)
        choose_original_key(session, "D")
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "D")

        active = sync_cpl_draft_widgets_to_active(session, session.get(CPL_ACTIVE_KEY))
        self.assertEqual(
            cpl_draft_written_key(active), "D",
            "a key chosen for this draft must survive the syncer",
        )

    def test_the_syncer_keeps_an_explicit_c_major(self) -> None:
        """The reported case, through the adopter that actually runs on the page."""
        from custom_progression_lab import sync_cpl_draft_widgets_to_active

        session, _blues = working_on_blues()
        press_new_song(session)
        choose_original_key(session, "C")
        active = sync_cpl_draft_widgets_to_active(session, session.get(CPL_ACTIVE_KEY))
        self.assertEqual(
            cpl_draft_written_key(active), "C",
            "an explicit C major must survive the post-selectbox syncer",
        )


class TestTheWidgetStampItself(unittest.TestCase):
    def test_a_stale_value_in_the_box_is_never_ours(self) -> None:
        """The rule, stated without reference to how it is enforced.

        New song re-seeds the box from the new draft, so a stamp does exist afterwards -
        for that draft and its own key. What must never happen is that the PREVIOUS song's
        key, republished into the box by a selectbox that survived the rerun, counts as a
        choice made for this draft.
        """
        from custom_progression_lab import cpl_original_key_widget_is_ours

        session, _blues = working_on_blues()
        session[CPL_ORIGINAL_KEY_WIDGET_STAMP] = {"id": "blues-fm-1", "value": "Fm"}
        press_new_song(session)

        session["cpl_original_key"] = "Fm"  # Streamlit republishing the previous mount
        self.assertFalse(
            cpl_original_key_widget_is_ours(session, session.get(CPL_ACTIVE_KEY)),
            "the previous song's key passed the ownership check on a brand-new draft",
        )

        seeded = str(cpl_draft_written_key(session[CPL_ACTIVE_KEY]) or "")
        session["cpl_original_key"] = seeded
        self.assertTrue(
            cpl_original_key_widget_is_ours(session, session.get(CPL_ACTIVE_KEY)),
            "the value seeded for this draft was not recognised as ours - that is the "
            "state that re-seeds every widget on every run and resets the title box",
        )

    def test_the_pre_mount_hook_records_whether_the_widget_was_live(self) -> None:
        session, _blues = working_on_blues()
        session.pop("cpl_original_key", None)
        apply_pending_custom_original_key(session, session.get(CPL_ACTIVE_KEY))
        self.assertFalse(session.get(CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE))

        session["cpl_original_key"] = "Fm"
        apply_pending_custom_original_key(session, session.get(CPL_ACTIVE_KEY))
        self.assertTrue(session.get(CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE))


def run_page_cycle(session: dict) -> bool:
    """One page run, as far as the Original Key is concerned.

    Mirrors the order in cpl_page_ui: consume the re-seed flag (which clears and re-seeds
    the draft widgets), run the pre-mount hook, let the selectbox render - whatever is in
    ``cpl_original_key`` is what it publishes - then run the syncer that follows it.

    Returns True when this run had to re-seed the widgets.
    """
    from custom_progression_lab import (
        cpl_active_from_session,
        ensure_cpl_widget_keys_initialized,
        sync_cpl_draft_widgets_to_active,
    )

    reseeded = bool(session.pop("_cpl_reseed_widgets_from_active", False))
    active = cpl_active_from_session(session)
    active = ensure_cpl_widget_keys_initialized(session, active, force=reseeded)
    session[CPL_ACTIVE_KEY] = active
    session[CPL_ACTIVE_KEY] = apply_pending_custom_original_key(
        session, session.get(CPL_ACTIVE_KEY)
    )
    session[CPL_ACTIVE_KEY] = sync_cpl_draft_widgets_to_active(
        session, session.get(CPL_ACTIVE_KEY)
    )
    return reseeded


class TestTheGuardDoesNotPunishLegitimateUse(unittest.TestCase):
    """The ownership guard must only reject the previous song's value.

    Two ways a guard like this goes wrong, both asked for by name in review: it refuses the
    musician's own later edits, or it never reaches a steady state and re-seeds the widgets
    on every run - which resets the title box and the style selector under someone still
    using them.
    """

    def test_the_run_after_new_song_settles(self) -> None:
        """A second run must not still be asking for a re-seed."""
        session, _ = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)

        first = run_page_cycle(session)
        second = run_page_cycle(session)
        third = run_page_cycle(session)

        self.assertFalse(
            session.get("_cpl_reseed_widgets_from_active"),
            "the widgets are still being re-seeded once the draft has settled: every run "
            "would clear the title box and the style selector",
        )
        self.assertFalse(
            second and third,
            f"no steady state: reseed ran on consecutive settled runs "
            f"(first={first} second={second} third={third})",
        )

    def test_a_settled_run_does_not_wipe_the_title_box(self) -> None:
        """The loop this guards against was visible as widgets resetting mid-edit."""
        session, _ = working_on_blues()
        press_new_song(session)
        run_page_cycle(session)
        run_page_cycle(session)

        session["cpl_title_input"] = "Half Typed Titl"
        session["cpl_style_early"] = "Latin jazz"
        run_page_cycle(session)

        self.assertEqual(
            session.get("cpl_title_input"), "Half Typed Titl",
            "a settled run re-seeded the title box and lost what was being typed",
        )
        self.assertEqual(
            session.get("cpl_style_early"), "Latin jazz",
            "a settled run reset the style selector",
        )

    def test_further_edits_after_c_major_are_accepted(self) -> None:
        """C major, then another key, then a minor key - all on the new draft."""
        session, _ = working_on_blues()
        press_new_song(session)
        run_page_cycle(session)

        for token in ("C", "A", "Eb", "Bm", "C"):
            choose_original_key(session, token)
            run_page_cycle(session)
            self.assertEqual(
                cpl_draft_written_key(session[CPL_ACTIVE_KEY]), token,
                f"choosing {token} after an earlier choice was rejected by the guard",
            )

    def test_edits_to_an_ordinary_song_are_accepted(self) -> None:
        """No New song involved: the everyday case must be untouched."""
        session, _ = working_on_blues()
        run_page_cycle(session)
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm")

        for token in ("D", "C", "Gm"):
            choose_original_key(session, token)
            run_page_cycle(session)
            self.assertEqual(
                cpl_draft_written_key(session[CPL_ACTIVE_KEY]), token,
                f"an ordinary Original Key edit to {token} was rejected",
            )

    def test_the_previous_key_is_not_left_on_screen(self) -> None:
        """After New song the box itself must read the new draft's key, not Fm."""
        session, _ = working_on_blues()
        run_page_cycle(session)
        self.assertEqual(session.get("cpl_original_key"), "Fm")

        press_new_song(session)
        run_page_cycle(session)

        self.assertNotEqual(
            session.get("cpl_original_key"), "Fm",
            "the key box still showed the previous song's key on the new draft",
        )

    def test_practice_key_still_follows_an_explicit_choice(self) -> None:
        """Guarding the widget must not stop Practice Key aligning to a real choice.

        This broke once already: on_change was changed to report source="user_widget" for a
        genuine pick, and the practice-key sync only listened for "widget".
        """
        from custom_progression_lab import cpl_workspace_practice_key

        session, _ = working_on_blues()
        run_page_cycle(session)
        choose_original_key(session, "Eb")
        run_page_cycle(session)

        self.assertEqual(
            cpl_workspace_practice_key(session, session[CPL_ACTIVE_KEY]), "Eb",
            "Practice Key no longer follows an explicit Original Key change",
        )

class TestTheSameKeyAsTheOutgoingSong(unittest.TestCase):
    """The hard case for a guard that refuses "the key of the song we just left".

    Blues is in F minor. If the musician presses New song and then deliberately chooses F
    minor, that is a legitimate choice of the very value the guard is watching for. The
    stale publish and the deliberate choice carry the same token, so the guard has to tell
    them apart by provenance rather than by value.
    """

    def test_a_deliberate_f_minor_on_the_new_draft_is_accepted(self) -> None:
        from custom_progression_lab import (
            CPL_ORIGINAL_KEY_OUTGOING,
            cpl_original_key_widget_is_stale,
        )

        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        run_page_cycle(session)

        # The guard is armed with exactly this value for exactly this draft.
        rec = session.get(CPL_ORIGINAL_KEY_OUTGOING)
        self.assertIsInstance(rec, dict, "the outgoing key was not recorded at all")
        self.assertEqual(str((rec or {}).get("value") or ""), "Fm")

        choose_original_key(session, "Fm")
        self.assertFalse(
            cpl_original_key_widget_is_stale(session, session.get(CPL_ACTIVE_KEY)),
            "a deliberate choice was mistaken for the stale value it happens to match",
        )
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm",
            "choosing F minor on the new draft was refused",
        )

    def test_a_deliberate_f_minor_survives_the_rest_of_the_run(self) -> None:
        """Accepted in the callback is not enough: the syncer runs after the selectbox."""
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        run_page_cycle(session)
        choose_original_key(session, "Fm")

        run_page_cycle(session)
        run_page_cycle(session)
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm",
            "a deliberate F minor was reverted by a later run",
        )

    def test_the_stale_value_is_still_refused_in_that_same_situation(self) -> None:
        """The protection must not have been traded away to allow the case above.

        Same starting point, but nothing here chooses anything: the value simply appears in
        the box, as a selectbox still mounted from Blues publishes it at render time.
        """
        from custom_progression_lab import (
            cpl_original_key_widget_is_stale,
            sync_cpl_draft_widgets_to_active,
        )

        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        run_page_cycle(session)

        session["cpl_original_key"] = "Fm"  # published by the old mount, chosen by nobody
        self.assertTrue(
            cpl_original_key_widget_is_stale(session, session.get(CPL_ACTIVE_KEY)),
            "the stale publish was not recognised once the deliberate case was allowed",
        )
        before = cpl_draft_written_key(session[CPL_ACTIVE_KEY])
        active = sync_cpl_draft_widgets_to_active(session, session.get(CPL_ACTIVE_KEY))
        self.assertEqual(
            cpl_draft_written_key(active), before,
            "the stale F minor reached the new draft through the syncer",
        )

    def test_switching_between_two_songs_that_share_a_key(self) -> None:
        """Loading another F minor song must not be read as a stale publish."""
        session, _blues = working_on_blues()
        run_page_cycle(session)

        other = default_active_progression()
        other["id"] = "other-fm"
        other["name"] = "Another F minor Song"
        other["original_sections"] = {"Verse": [{"chord": "Fm", "bars": 1}]}
        other["user_locked_home_key"] = True
        other = set_original_key_center(other, "Fm")
        apply_cpl_session_progression(session, other)
        run_page_cycle(session)

        self.assertEqual(
            str(session[CPL_ACTIVE_KEY].get("id") or ""), "other-fm",
            "the second song did not become the live draft",
        )
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "Fm",
            "a song whose own key matches the outgoing song's key lost its key",
        )

    def test_loading_a_song_in_a_different_key_still_refuses_the_old_value(self) -> None:
        """Blues (Fm) -> a D major song: the old Fm must not follow it in."""
        session, _blues = working_on_blues()
        run_page_cycle(session)

        other = default_active_progression()
        other["id"] = "other-d"
        other["name"] = "A D Major Song"
        other["original_sections"] = {"Verse": [{"chord": "D", "bars": 1}]}
        other["user_locked_home_key"] = True
        other = set_original_key_center(other, "D")
        apply_cpl_session_progression(session, other)
        run_page_cycle(session)

        session["cpl_original_key"] = "Fm"  # the old mount publishing again
        run_page_cycle(session)
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]), "D",
            "the previous song's F minor transposed the newly loaded D major song",
        )



def app_shell_heal_step(session: dict, owned_key: str) -> dict:
    """The app shell's 'Heal remount-locked live CPL blob' step.

    Mirrors streamlit_music_practice_app.py - NOT the Custom lab. The 2026-12-04 provenance
    trace showed the overwrite happening here, outside every function the Custom tests
    covered: the shell reads a draft whose Original Key is C as 'key never set' and rewrites
    it from the remembered Custom key, which straight after New song is only the previous
    song's key still showing in the still-mounted selectbox. set_original_key_center then
    transposes the new song's chart into it. Only C is healable, which is why every other
    key committed normally and C alone came back as the previous song's key.
    """
    live = session.get(CPL_ACTIVE_KEY)
    owned = str(owned_key or '').strip()
    if isinstance(live, dict) and owned:
        center = str(live.get('original_key_center') or '').strip()
        blocked = cpl_original_key_heal_is_blocked(session, live, owned)
        if (
            center in {'', 'C', 'C major'}
            and owned not in {'', 'C', 'C major'}
            and not blocked
        ):
            session[CPL_ACTIVE_KEY] = set_original_key_center(dict(live), owned)
            session['cpl_original_key'] = owned
    return session.get(CPL_ACTIVE_KEY) or {}


def republish_selectbox(session: dict, shown: str) -> None:
    """Streamlit publishing a still-mounted selectbox's frontend value at run start.

    After New song the browser's Original Key box has not been re-rendered, so it still
    shows the previous song's key and Streamlit writes that back into session_state before
    any of the page's own code runs.
    """
    session['cpl_original_key'] = shown


class TestTheAppShellHealStep(unittest.TestCase):
    """The measured runtime failure, reproduced where it actually happens."""

    def test_a_new_draft_is_not_healed_into_the_previous_songs_key(self):
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        republish_selectbox(session, 'Fm')
        app_shell_heal_step(session, 'Fm')
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]),
            'C',
            'the shell healed a brand-new draft into the key of the song just left',
        )

    def test_sequence_a_new_song_then_c_major_survives_the_shell(self):
        """The user's own sequence: Blues in F minor, New song, C major."""
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        republish_selectbox(session, 'Fm')
        app_shell_heal_step(session, 'Fm')
        run_page_cycle(session)
        choose_original_key(session, 'C')
        self.assertTrue(cpl_user_chose_original_key(session, session[CPL_ACTIVE_KEY]))
        for _run in range(3):
            republish_selectbox(session, 'Fm')
            app_shell_heal_step(session, 'Fm')
            run_page_cycle(session)
            self.assertEqual(
                cpl_draft_written_key(session[CPL_ACTIVE_KEY]),
                'C',
                'C major did not survive the shell heal step',
            )

    def test_sequence_b_d_major_then_c_major(self):
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        republish_selectbox(session, 'Fm')
        app_shell_heal_step(session, 'Fm')
        run_page_cycle(session)
        choose_original_key(session, 'D')
        run_page_cycle(session)
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), 'D')
        choose_original_key(session, 'C')
        republish_selectbox(session, 'Fm')
        app_shell_heal_step(session, 'Fm')
        run_page_cycle(session)
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), 'C')

    def test_sequence_c_a_deliberate_f_minor_is_still_accepted(self):
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        republish_selectbox(session, 'Fm')
        app_shell_heal_step(session, 'Fm')
        run_page_cycle(session)
        choose_original_key(session, 'Fm')
        run_page_cycle(session)
        self.assertEqual(cpl_draft_written_key(session[CPL_ACTIVE_KEY]), 'Fm')

    def test_a_genuinely_clobbered_saved_song_is_still_healed(self):
        """The repair exists for a real case and must keep working."""
        session: dict = {}
        song = default_active_progression()
        song['id'] = 'trial-song-1'
        song['name'] = 'Trial Song'
        song['original_sections'] = {
            'Verse': [{'chord': 'D', 'bars': 1}, {'chord': 'A', 'bars': 1}]
        }
        song = set_original_key_center(song, 'D')
        apply_cpl_session_progression(session, song)
        snapshot_last_custom_state(session)
        # A remount clobbers the live blob to C with nothing recording a choice.
        live = dict(session[CPL_ACTIVE_KEY])
        live['original_key_center'] = 'C'
        session[CPL_ACTIVE_KEY] = live
        session.pop('_cpl_original_key_user_choice', None)
        app_shell_heal_step(session, 'D')
        self.assertEqual(
            cpl_draft_written_key(session[CPL_ACTIVE_KEY]),
            'D',
            'the saved Original Key repair was disabled by the new guard',
        )

    def test_the_guard_names_only_the_outgoing_key(self):
        """Blocking is specific: another non-C key is still a legal repair value."""
        session, _blues = working_on_blues()
        run_page_cycle(session)
        press_new_song(session)
        self.assertTrue(
            cpl_original_key_heal_is_blocked(
                session, session[CPL_ACTIVE_KEY], 'Fm'
            )
        )
        self.assertFalse(
            cpl_original_key_heal_is_blocked(
                session, session[CPL_ACTIVE_KEY], 'Eb'
            )
        )


if __name__ == "__main__":
    unittest.main()
