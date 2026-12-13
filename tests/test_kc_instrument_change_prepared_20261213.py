"""Backing instruments changed while Key Cycling plays (owner 2026-12-13).

An instrument set to Off must stay Off in every later key cycle. The key sounding now finishes as it is; the keys
already prepared for the old band must not play. Browser trace kctr1 (12-13): flute Off at 689 s while D played; the
prepared Eb (old band, with flute) was promoted at the handoff 48 s later, because a prepared take's request
identity names the key and the cycle, not the band. Only the keys prepared after the change had the new band.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

import backing_key_cycle as kc

_ROOT = Path(__file__).resolve().parents[1]
_KC = (_ROOT / "backing_key_cycle.py").read_text(encoding="utf-8")
_APP = (_ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def _js_function(src: str, name: str) -> str:
    m = re.search(r"function " + re.escape(name) + r"\(.*?\n    \}\}\n", src, re.S)
    assert m, f"{name} not found"
    return m.group(0)


def _bag(**urls: str) -> dict:
    return {k: {"static_url": u, "signature": ("sig", k), "path": f"/tmp/{k}.wav"} for k, u in urls.items()}


class DiscardPreparedNeighborsTests(unittest.TestCase):
    def test_keeps_the_sounding_take_and_drops_every_other_prepared_key(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/app/static/kc/d.wav", Eb="/app/static/kc/eb.wav",
                                                    E="/app/static/kc/e.wav", Db="/app/static/kc/db.wav"),
            kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb",
            "_kc_current_static_url": "/app/static/kc/d.wav",
        }
        self.assertEqual(kc.discard_prepared_neighbors(session), 3)
        self.assertEqual(list(session[kc.BACKING_KEY_CYCLE_PREPARED_KEY]), ["D"])
        self.assertNotIn(kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, session)

    def test_the_playing_take_counts_as_sounding_too(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(Eb="/u/eb.wav", E="/u/e.wav"),
            "_kc_playing_static_url": "/u/eb.wav",
        }
        kc.discard_prepared_neighbors(session)
        self.assertEqual(list(session[kc.BACKING_KEY_CYCLE_PREPARED_KEY]), ["Eb"])

    def test_nothing_prepared_changes_nothing(self) -> None:
        session = {kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb"}
        self.assertEqual(kc.discard_prepared_neighbors(session), 0)
        self.assertEqual(session, {kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb", kc.KC_BAND_GEN_KEY: 1})
        only_sounding = {kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/u/d.wav"), "_kc_current_static_url": "/u/d.wav",
                         kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY: "Eb"}
        self.assertEqual(kc.discard_prepared_neighbors(only_sounding), 0)
        self.assertIn(kc.BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, only_sounding)

    def test_dropped_takes_leave_the_live_list_the_page_is_sent(self) -> None:
        session = {
            kc.BACKING_KEY_CYCLE_PREPARED_KEY: _bag(D="/u/d.wav", Eb="/u/eb.wav", E="/u/e.wav"),
            "_kc_current_static_url": "/u/d.wav",
        }
        self.assertIn("/u/eb.wav", kc._kc_live_static_urls(session))
        kc.discard_prepared_neighbors(session)
        live = kc._kc_live_static_urls(session)
        self.assertIn("/u/d.wav", live)
        self.assertNotIn("/u/eb.wav", live)
        self.assertNotIn("/u/e.wav", live)


def _sig(band_tag: str) -> tuple:
    return ("Wave", "Eb", "Intermediate", "Bossa nova", 120, "4/4", 2, (), 0, False, "", "x", "digest",
            "renderer+strings+songarr3" + band_tag)


class StaleBandNeverReentersTests(unittest.TestCase):
    """An outdated render that finishes after an instrument change cannot re-enter the prepared keys."""

    def _session(self, choices: dict) -> dict:
        return {"_backing_instruments": {"epoch": 0, "choices": dict(choices)}}

    def test_a_take_for_the_old_band_is_refused_after_a_change(self) -> None:
        import backing_instruments as bi

        session = self._session({"flute": "off"})
        new_tag = bi.tag(bi.spec(session))
        self.assertTrue(new_tag.startswith("+band"))
        self.assertFalse(kc.prepared_band_is_current(session, _sig("")))        # rendered before the change
        self.assertTrue(kc.prepared_band_is_current(session, _sig(new_tag)))
        kc.store_prepared_cycle_audio(session, sounding_key="Eb", signature=_sig(""), static_url="/u/old-eb.wav")
        self.assertNotIn("Eb", session.get(kc.BACKING_KEY_CYCLE_PREPARED_KEY) or {})
        self.assertEqual(session.get("_kc_stale_band_refused"), 1)
        kc.store_prepared_cycle_audio(session, sounding_key="Eb", signature=_sig(new_tag), static_url="/u/new-eb.wav")
        self.assertEqual(session[kc.BACKING_KEY_CYCLE_PREPARED_KEY]["Eb"]["static_url"], "/u/new-eb.wav")

    def test_after_restore_defaults_a_take_for_the_changed_band_is_refused(self) -> None:
        import backing_instruments as bi

        changed = bi.tag(bi.spec(self._session({"flute": "off"})))
        session = self._session({})                                              # Restore Defaults: all Auto
        self.assertFalse(kc.prepared_band_is_current(session, _sig(changed)))
        self.assertTrue(kc.prepared_band_is_current(session, _sig("")))

    def test_the_final_of_several_changes_is_the_only_band_accepted(self) -> None:
        import backing_instruments as bi

        first = bi.tag(bi.spec(self._session({"flute": "off"})))
        final_session = self._session({"flute": "off", "trumpet": "always"})
        final = bi.tag(bi.spec(final_session))
        self.assertNotEqual(first, final)
        self.assertFalse(kc.prepared_band_is_current(final_session, _sig(first)))
        self.assertTrue(kc.prepared_band_is_current(final_session, _sig(final)))

    def test_no_change_keeps_every_take_acceptable(self) -> None:
        session = self._session({})
        self.assertTrue(kc.prepared_band_is_current(session, _sig("")))
        kc.store_prepared_cycle_audio(session, sounding_key="E", signature=_sig(""), static_url="/u/e.wav")
        self.assertIn("E", session[kc.BACKING_KEY_CYCLE_PREPARED_KEY])
        self.assertNotIn("_kc_stale_band_refused", session)
        # Unknown signature shapes are left to the other checks.
        self.assertTrue(kc.prepared_band_is_current(session, None))
        self.assertTrue(kc.prepared_band_is_current(session, ()))


class AppHookContractTests(unittest.TestCase):
    def test_an_instrument_change_while_cycling_drops_the_old_bands_prepared_keys(self) -> None:
        body = _APP[_APP.index("def _backing_instruments_changed("):]
        body = body[: body.index("\ndef ", 10)]
        active = body[body.index("if is_cycle_active(st.session_state):"):]
        active = active[: active.index("return")]
        self.assertIn("discard_prepared_neighbors(st.session_state)", active)
        # The sounding take is left alone: no cache invalidation / regen before that return.
        self.assertNotIn("invalidate_backing_cache", active)
        # Both the per-instrument change and Restore Defaults go through this hook.
        self.assertIn("_backing_instruments_changed()", _APP)
        self.assertIn('_backing_instruments_changed(reason="backing_instruments_restore")', _APP)


class StaleControlCallbackContractTests(unittest.TestCase):
    def test_a_control_drawn_before_restore_cannot_bring_old_choices_back(self) -> None:
        # Trace kcfix-kc (12-13): Restore cleared the choices at 1753 s; 7 s later three controls drawn before it
        # reported their old values and re-applied flute Off / trumpet / clarinet while the page showed Auto.
        body = _APP[_APP.index("def _on_backing_instrument_change("):]
        body = body[: body.index("\ndef ", 10)]
        guard = body.index("if widget_key != _backing_instruments_widget_key(instrument):")
        self.assertLess(guard, body.index("_bi.set_choice("))
        self.assertIn("return", body[guard: body.index("picked = st.session_state.get(widget_key)")])
        # Restore gives every control a new key (the nonce), which is what makes the old ones stale.
        restore = _APP[_APP.index("def _on_backing_instruments_restore("):]
        restore = restore[: restore.index("\ndef ", 10)]
        self.assertIn("_BACKING_INSTRUMENTS_NONCE_KEY", restore)
        self.assertIn("_BACKING_INSTRUMENTS_NONCE_KEY", _APP[_APP.index("def _backing_instruments_widget_key("):][:600])


class PageForgetsOldBandNeighborsContractTests(unittest.TestCase):
    """The page forgets its neighbours only when the band generation goes up (a real instrument change while
    cycling). A command that simply has no next yet -- sent before the next key is ready -- must not make the page
    drop a take it already holds: that broke the seamless no-change handoff (browser run 2026-12-13, Eb dropped)."""

    def test_the_server_raises_the_band_generation_on_every_change(self) -> None:
        from backing_key_cycle import KC_BAND_GEN_KEY, discard_prepared_neighbors

        s: dict = {}
        discard_prepared_neighbors(s)  # nothing prepared: the page may still hold old-band takes
        self.assertEqual(s[KC_BAND_GEN_KEY], 1)
        s[kc.BACKING_KEY_CYCLE_PREPARED_KEY] = _bag(D="d.wav", Eb="eb.wav")
        s["_kc_current_static_url"] = "d.wav"
        discard_prepared_neighbors(s)
        self.assertEqual(s[KC_BAND_GEN_KEY], 2)

    def test_the_player_command_carries_the_band_generation(self) -> None:
        self.assertIn('"bandGen": int(session.get(KC_BAND_GEN_KEY) or 0),', _KC)

    def test_only_a_higher_generation_drops_neighbours(self) -> None:
        gen = _js_function(_KC, "noteBandGen")
        self.assertIn("if (!cmd || cmd.bandGen === undefined || cmd.bandGen === null) return true;", gen)
        # Counted per cycle: a new cycle (Key Cycling restarted, a restarted server) starts afresh, and a late
        # command of an old cycle cannot disturb the new one's count.
        self.assertIn("const known = Object.prototype.hasOwnProperty.call(seen, bandCycle);", gen)
        self.assertIn("if (known && bandGen < seen[bandCycle]) return false;", gen)
        self.assertIn("if (known && bandGen > seen[bandCycle]) forgetOldBandNeighbors(bandGen);", gen)
        # The list of takes the server keeps is not a band signal any more.
        self.assertNotIn("liveNames", _js_function(_KC, "noteCmdNeighbors"))
        self.assertNotIn("neighbor_not_live_dropped", _KC)

    def test_every_command_is_checked_before_anything_uses_its_takes(self) -> None:
        # kcfix5: Next played an old-band take because the neighbour path had not seen the new generation yet.
        apply = _KC[_KC.index("parentWin.__kcApplyCmd = function applyCmd(cmd) {{"):][:400]
        self.assertIn("try {{ noteBandGen(cmd); }} catch (eBand) {{}}", apply)
        note = _js_function(_KC, "noteCmdNeighbors")
        self.assertIn("if (!noteBandGen(cmd)) return;", note[:300])

    def test_forgetting_clears_neighbours_the_address_map_and_waiting_takes(self) -> None:
        fn = _js_function(_KC, "forgetOldBandNeighbors")
        for url, key in (("nextUrl", "nextSounding"), ("followingUrl", "followingSounding"),
                         ("aheadUrl", "aheadSounding"), ("prevUrl", "prevSounding")):
            self.assertIn(f"['{url}', '{key}']", fn)
        self.assertIn("state[p[0]] = ''; state[p[1]] = '';", fn)
        self.assertIn("parentWin.__kcUrlToKey = kept;", fn)
        self.assertIn('audio[id^="kc-park-"], audio[id^="kc-prep-"]', fn)
        self.assertIn("retireKcElement(el, true);", fn)
        self.assertIn("band_changed_neighbors_dropped", fn)

    def test_a_waiting_previous_next_forgets_an_old_band_take_but_keeps_waiting(self) -> None:
        fn = _js_function(_KC, "forgetOldBandNeighbors")
        self.assertIn("const pendB = kcPendingTake();", fn)
        self.assertIn("pendB.url = '';", fn)
        # key / navSeq / why are not touched: the keep-old-key wait must go on.
        self.assertNotIn("pendB.key", fn)
        self.assertNotIn("kcClearPendingTake", fn)

    def test_the_idle_playback_buffer_is_relabelled_never_reloaded(self) -> None:
        # kcfix5: reloading a finished idle buffer fired 'ended' -> the page left F# mid-take for G.
        fn = _js_function(_KC, "forgetOldBandNeighbors")
        buf = fn[fn.index('audio[id^="kc-buf-"]'):]
        self.assertIn("if (!el || el === act || !el.paused) return;", buf)
        self.assertIn("el.removeAttribute('data-kc-url');", buf)
        self.assertIn("el.removeAttribute('data-kc-sounding');", buf)
        self.assertNotIn("retireKcElement", buf)
        self.assertNotIn(".load()", buf)
        decode = _js_function(_KC, "ensureNeighborDecode")
        self.assertIn("if (state._kcReArmIdle && state.nextUrl) {{", decode)
        self.assertIn("armIdleFromUrl(idleR, state.nextUrl, state.nextSounding, 'next');", decode)

    def test_with_no_next_take_the_pass_end_waits_for_the_new_one(self) -> None:
        # The existing late-take wait: an idle take that is not live is refused, and the page asks for the next take.
        self.assertIn("kcUrlKeyOf(idleUrl) === expectS && kcUrlIsLive(idleUrl)", _KC)
        self.assertIn("requestNextTake(attempt);", _KC)


if __name__ == "__main__":
    unittest.main()


class TakeNameIdentityTests(unittest.TestCase):
    """The page matches prepared takes by the end of their address -- the file name (warm arming compares the last
    24 characters) -- and that must never accept an outdated arrangement (owner 2026-12-13). The name is the digest
    of the signature the take was published for, and the signature ends with the band tag, so different instrument
    selections can never share a name."""

    def test_every_distinct_selection_has_its_own_band_tag(self) -> None:
        import itertools

        import backing_instruments as bi

        ids = sorted(bi.BY_ID)
        specs = [""]
        for a in ids:
            for v in ("off", "always"):
                specs.append(bi.spec_of({a: v}))
        for a, b in itertools.combinations(ids, 2):
            for va, vb in itertools.product(("off", "always"), repeat=2):
                specs.append(bi.spec_of({a: va, b: vb}))
        for a, b, c in itertools.combinations(ids, 3):
            specs.append(bi.spec_of({a: "off", b: "always", c: "always"}))
        by_tag: dict[str, str] = {}
        for s in specs:
            t = bi.tag(s)
            self.assertEqual(by_tag.setdefault(t, s), s, f"{s!r} and {by_tag[t]!r} share band tag {t!r}")
        self.assertEqual(len(by_tag), len(set(specs)))
        self.assertGreater(len(by_tag), 700)  # 757 distinct selections of the 906 built (some coincide)

    def test_signatures_that_differ_only_in_band_publish_under_different_names(self) -> None:
        import os
        import tempfile
        from pathlib import Path
        from unittest import mock

        import backing_instruments as bi

        with tempfile.TemporaryDirectory() as d:
            wav = Path(d) / "take.wav"
            wav.write_bytes(b"RIFF" + b"\0" * 64)
            out = Path(d) / "static"
            out.mkdir()
            with mock.patch.object(kc, "_kc_static_dir", return_value=out), \
                    mock.patch.object(kc, "_bound_own_static_dir", return_value=None), \
                    mock.patch.object(kc, "_collect_inactive_static_dirs", return_value=None):
                names = {
                    os.path.basename(kc.publish_cycle_wav_static_url(str(wav), signature=_sig(bi.tag(s))))
                    for s in ("", "off:flute", "off:flute|always:trumpet", "off:flute|always:clarinet,trumpet")
                }
        self.assertEqual(len(names), 4, names)

    def test_a_prepared_entry_is_reused_only_for_its_own_signature(self) -> None:
        session = {kc.BACKING_KEY_CYCLE_PREPARED_KEY: {"Eb": {"static_url": "/u/eb.wav", "signature": _sig("")}}}
        self.assertEqual(kc.prepared_cycle_signature(session, "Eb"), _sig(""))
        self.assertIsNone(kc.prepared_cycle_signature(session, "E"))
        body = _APP[_APP.index("for tgt, _hit_sig in ready_targets:"):]
        body = body[: body.index("_hit_tl = _BACKING_TIMELINE_CACHE.get(_hit_sig)")]
        self.assertIn("prepared_cycle_signature(ss, str(tgt)) == _hit_sig", body)
