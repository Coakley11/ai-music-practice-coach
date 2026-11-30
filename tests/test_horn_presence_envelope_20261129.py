"""Horn presence by role, level 3 (user, 2026-11-30): every phrase at its role's target loudness against the rest of
the band -- heads clearly heard but under the band, answers under a soloist softer, pads behind piano and bass, Ballads
restrained, Heavy a little more energy but never above the ceiling. Rests stay rests. (Level 2's fixed +3.5 dB head
lift made the closing head a second lead: 2.8-3.8 LU under the whole band, 1.0 LU in a Ballad.)"""
from types import SimpleNamespace

import numpy as np
import pytest

import backing_audio as ba
import backing_loudness as bl
from backing_arrangement_plan import HEAD, OUT_HEAD, SOLO_PASS

SR = 8000
BAR = 1.0  # seconds


def _arr(roles):
    return SimpleNamespace(bars=[SimpleNamespace(index=i, role=r) for i, r in enumerate(roles)])


def _tone(n, amp, f=440.0):
    t = np.arange(n) / SR
    return amp * np.sin(2 * np.pi * f * t)


def _lu(x, bar0, bar1):
    return bl.integrated_lufs(x[int(bar0 * SR): int(bar1 * SR)], SR)


def _case(horn_amp_solo=0.06, band_amp=0.3):  # an answer within reach of its target (see the cap test)
    roles = [HEAD] * 4 + [SOLO_PASS] * 8 + [OUT_HEAD] * 4
    n = len(roles) * SR
    horns = _tone(n, 0.1)
    horns[4 * SR: 8 * SR] = _tone(4 * SR, horn_amp_solo)  # an answer under the solo
    horns[8 * SR: 12 * SR] = 0.0  # a rest under the solo
    band = _tone(n, band_amp, 110.0) + _tone(n, band_amp * 0.5, 330.0)
    phrases = [(0, "soli"), (4, "response"), (8, "rest"), (12, "soli")]
    return roles, n, horns, band, phrases


@pytest.mark.parametrize("style,intensity", [("Jazz swing", "Medium"), ("Ballad", "Medium"), ("Jazz swing", "Heavy"), ("Bossa nova", "Light")])
def test_every_phrase_lands_on_its_role_target(style, intensity):
    roles, n, horns, band, phrases = _case()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,), style=style, intensity=intensity)
    head_t = ba.horn_phrase_target_lu(HEAD, "soli", style=style, intensity=intensity)
    ans_t = ba.horn_phrase_target_lu(SOLO_PASS, "response", style=style, intensity=intensity)
    assert abs((_lu(out, 0.2, 3.8) - _lu(band, 0.2, 3.8)) - head_t) < 0.6
    assert abs((_lu(out, 4.2, 7.8) - _lu(band, 4.2, 7.8)) - ans_t) < 0.6
    assert abs((_lu(out, 12.2, 15.8) - _lu(band, 12.2, 15.8)) - head_t) < 0.6


def test_roles_are_ordered_heads_over_answers_over_pads_and_ballads_restrained():
    t = ba.horn_phrase_target_lu
    assert t(HEAD, "soli") > t(SOLO_PASS, "response") > t(SOLO_PASS, "pad")
    assert t(HEAD, "soli", style="Ballad") <= t(HEAD, "soli") - 2.5
    assert t(HEAD, "soli", intensity="Heavy") > t(HEAD, "soli")
    assert t(SOLO_PASS, "call") == t(SOLO_PASS, "response")  # a call under a soloist is an answer
    assert t(HEAD, "rest") is None


def test_no_phrase_is_ever_above_the_ceiling():
    for role in (HEAD, OUT_HEAD, SOLO_PASS, ""):
        for tex in ("soli", "riff", "hits", "call", "feature", "pad", "response", "staggered", "solo_pad"):
            for style in ("Jazz swing", "Ballad", "Bossa nova", "Latin jazz", "Samba"):
                for inten in ("Light", "Medium", "Heavy"):
                    assert ba.horn_phrase_target_lu(role, tex, style=style, intensity=inten) <= ba.HORN_CEILING_LU


def test_a_loud_head_is_brought_down_not_only_quiet_ones_up():
    roles, n, horns, band, phrases = _case()
    horns[: 4 * SR] = _tone(4 * SR, 0.6)  # as loud as the band
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    assert _lu(out, 0.2, 3.8) - _lu(band, 0.2, 3.8) <= ba.HORN_CEILING_LU + 0.6


def test_a_rest_stays_silent():
    roles, n, horns, band, phrases = _case()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    assert float(np.max(np.abs(out[int(8.1 * SR): int(11.9 * SR)]))) == 0.0


def test_without_band_parts_the_bus_is_left_alone():
    roles, n, horns, band, phrases = _case()
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n)
    assert np.array_equal(out, before)


def test_without_plan_roles_phrases_are_judged_by_texture():
    roles, n, horns, band, phrases = _case()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr([]), phrases, n, band_parts=(band,))
    t = ba.horn_phrase_target_lu("", "soli")
    assert abs((_lu(out, 0.2, 3.8) - _lu(band, 0.2, 3.8)) - t) < 0.6


def test_the_joins_are_ramped_not_stepped():
    roles, n, horns, band, phrases = _case()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    # the gain moves from the head's to the answer's over the ramp before bar 4, not in one sample
    ramp = int(ba._HORN_ENVELOPE_RAMP_SEC * SR)
    seg = np.abs(out[4 * SR - ramp: 4 * SR]) / (np.abs(horns[4 * SR - ramp: 4 * SR]) + 1e-12)
    ok = np.abs(horns[4 * SR - ramp: 4 * SR]) > 1e-3
    g = seg[ok]
    assert len(g) > 3 and abs(g[0] - g[-1]) > 0  # varies across the ramp
    assert np.all(np.abs(np.diff(g)) < abs(g[0] - g[-1]) / 2 + 1e-6)  # no single jump carries the step


def test_band_segment_rms_matches_the_full_sum():
    n = 4 * SR
    a, b = _tone(n, 0.2, 110.0), _tone(n, 0.1, 220.0)
    want = ba._sounding_rms((a + b)[SR: 3 * SR], SR)
    got = ba._band_segment_rms((a, None, b), SR, 3 * SR, SR)
    assert abs(got - want) < 1e-12


def test_the_take_signature_carries_the_level_version():
    import backing_horn_arranger as arr

    assert arr.HORN_LEVEL_VERSION == 3
    assert "-lvl3" in arr.arranger_tag("trumpet", "tenor")


def test_the_quartet_tenor_tag_changes_with_the_level():
    from backing_performance_plan import resolve_performance_plan

    plan = resolve_performance_plan(style="Jazz swing", mood="", intensity="Medium", level="Intermediate", ensemble="Jazz quartet")
    if plan.plays("horns") and len(plan.horns) == 1:
        assert "-hlvl3" in plan.tag()


def test_a_buried_phrase_is_raised_at_most_the_cap():
    # An answer 23 LU under the band is not dragged all the way up: one phrase moves at most HORN_GAIN_RANGE_DB.
    roles, n, horns, band, phrases = _case(horn_amp_solo=0.02)
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    lift = _lu(out, 4.2, 7.8) - _lu(before, 4.2, 7.8)
    assert lift == pytest.approx(ba.HORN_GAIN_RANGE_DB[1], abs=0.2)
