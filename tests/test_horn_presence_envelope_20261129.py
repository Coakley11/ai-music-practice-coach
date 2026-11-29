"""Horn presence by section (local experiment, user approval 2026-11-29): the quintet's heads come forward ~3.5 dB,
an answer under a soloist is brought up to a floor under the rest of the band and capped under it, rests stay rests."""
from types import SimpleNamespace

import numpy as np

import backing_audio as ba
from backing_arrangement_plan import HEAD, OUT_HEAD, SOLO_PASS

SR = 8000
BAR = 1.0  # seconds


def _arr(roles):
    return SimpleNamespace(bars=[SimpleNamespace(index=i, role=r) for i, r in enumerate(roles)])


def _tone(n, amp, f=440.0):
    t = np.arange(n) / SR
    return amp * np.sin(2 * np.pi * f * t)


def _db(a, b):
    return 20 * np.log10(a / b)


def _seg(x, bar0, bar1):
    return ba._sounding_rms(x[int(bar0 * SR): int(bar1 * SR)], SR)


def _case(horn_amp_solo=0.02, band_amp=0.3):
    roles = [HEAD] * 4 + [SOLO_PASS] * 8 + [OUT_HEAD] * 4
    n = len(roles) * SR
    horns = _tone(n, 0.1)
    horns[4 * SR: 8 * SR] = _tone(4 * SR, horn_amp_solo)  # an answer under the solo
    horns[8 * SR: 12 * SR] = 0.0  # a rest under the solo
    band = _tone(n, band_amp, 110.0)
    phrases = [(0, "soli"), (4, "response"), (8, "rest"), (12, "soli")]
    return roles, n, horns, band, phrases


def test_heads_come_forward_by_the_lift():
    roles, n, horns, band, phrases = _case()
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    assert abs(_db(_seg(out, 0.5, 3.5), _seg(before, 0.5, 3.5)) - ba.HEAD_HORN_LIFT_DB) < 0.1
    assert abs(_db(_seg(out, 12.5, 15.5), _seg(before, 12.5, 15.5)) - ba.HEAD_HORN_LIFT_DB) < 0.1


def test_a_buried_answer_reaches_the_floor_under_the_band():
    roles, n, horns, band, phrases = _case(horn_amp_solo=0.06)  # 14 dB under the band -> lifted 7 dB (under the cap)
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    vs_band = _db(_seg(out, 4.5, 7.5), _seg(band, 4.5, 7.5))
    assert abs(vs_band - ba.SOLO_ANSWER_VS_BAND_FLOOR_DB) < 0.3


def test_an_answer_never_becomes_a_lead():
    roles, n, horns, band, phrases = _case(horn_amp_solo=0.3)  # as loud as the band
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    vs_band = _db(_seg(out, 4.5, 7.5), _seg(band, 4.5, 7.5))
    assert vs_band <= ba.SOLO_ANSWER_VS_BAND_CEIL_DB + 0.3


def test_the_lift_is_capped():
    roles, n, horns, band, phrases = _case(horn_amp_solo=0.0003)
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    assert _db(_seg(out, 4.5, 7.5), _seg(before, 4.5, 7.5)) <= ba.SOLO_ANSWER_MAX_LIFT_DB + 0.1


def test_a_rest_stays_silent():
    roles, n, horns, band, phrases = _case()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n, band_parts=(band,))
    assert float(np.max(np.abs(out[int(8.1 * SR): int(11.9 * SR)]))) == 0.0


def test_without_band_parts_answers_are_left_alone():
    roles, n, horns, band, phrases = _case(horn_amp_solo=0.03)
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr(roles), phrases, n)
    assert abs(_db(_seg(out, 4.5, 7.5), _seg(before, 4.5, 7.5))) < 0.05


def test_no_arrangement_roles_means_no_change():
    roles, n, horns, band, phrases = _case()
    before = horns.copy()
    out = ba._horn_presence_envelope(horns, SR, BAR, _arr([]), phrases, n, band_parts=(band,))
    assert np.array_equal(out, before)


def test_band_segment_rms_matches_the_full_sum():
    n = 4 * SR
    a, b = _tone(n, 0.2, 110.0), _tone(n, 0.1, 220.0)
    want = ba._sounding_rms((a + b)[SR: 3 * SR], SR)
    got = ba._band_segment_rms((a, None, b), SR, 3 * SR, SR)
    assert abs(got - want) < 1e-12


def test_the_take_signature_carries_the_level_version():
    import backing_horn_arranger as arr

    assert f"-lvl{arr.HORN_LEVEL_VERSION}" in arr.arranger_tag("trumpet", "tenor")
