"""librosa's pYIN pitch track, with the same answer in a fraction of the time (2026-12-17).

About 70 % of a recording analysis was one step: the Viterbi decoder inside ``librosa.pyin`` tries every pitch
to every other pitch at every frame, although pYIN itself only allows small moves between neighbouring frames.
``_viterbi_banded`` examines the allowed moves, plus the one best "impossible" move librosa would consider, so
the decoded path is the one librosa finds. Everything else is librosa's own code, run unchanged with this
decoder in place of its own (its function is copied, the library is not modified). If anything about the installed
librosa does not fit, ``librosa.pyin`` itself is used.
"""

from __future__ import annotations

import functools
import inspect
import threading
import types
from typing import Any

import numpy as np

_LOCK = threading.Lock()


@functools.lru_cache(maxsize=1)
def _decoder() -> Any:
    from numba import njit

    @njit(nogil=True)
    def run(log_prob, log_init, src_lo, src_hi, log_in, log_tiny):
        frames, states = log_prob.shape
        value = log_prob[0] + log_init
        back = np.zeros((frames, states), dtype=np.int32)
        nxt = np.empty(states)
        bands = src_lo.shape[1]
        for t in range(1, frames):
            top, top_i = value[0], 0
            for i in range(1, states):
                if value[i] > top:
                    top, top_i = value[i], i
            for j in range(states):
                best, best_i = top + log_tiny, top_i
                for b in range(bands):
                    k = 0
                    for i in range(src_lo[j, b], src_hi[j, b]):
                        cand = value[i] + log_in[j, b, k]
                        if cand > best or (cand == best and i < best_i):
                            best, best_i = cand, i
                        k += 1
                nxt[j] = log_prob[t, j] + best
                back[t, j] = best_i
            for j in range(states):
                value[j] = nxt[j]
        path = np.empty(frames, dtype=np.int64)
        best_j = 0
        for j in range(1, states):
            if value[j] > value[best_j]:
                best_j = j
        path[frames - 1] = best_j
        for t in range(frames - 2, -1, -1):
            path[t] = back[t + 1, path[t + 1]]
        return path

    return run


def _bands(transition: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For every target state, its runs of allowed source states and their log probabilities."""
    states = transition.shape[0]
    allowed = transition > 0
    runs: list[list[tuple[int, int]]] = []
    for j in range(states):
        idx = np.flatnonzero(allowed[:, j])
        cuts = np.flatnonzero(np.diff(idx) > 1)
        starts = np.concatenate([idx[:1], idx[cuts + 1]]) if idx.size else np.zeros(0, int)
        ends = np.concatenate([idx[cuts], idx[-1:]]) + 1 if idx.size else np.zeros(0, int)
        runs.append([(int(a), int(b)) for a, b in zip(starts, ends)])
    most = max((len(r) for r in runs), default=0)
    width = max((b - a for r in runs for a, b in r), default=0)
    if most == 0 or most * width >= 0.8 * states:
        raise ValueError("the transition matrix is not banded")
    lo = np.zeros((states, most), dtype=np.int64)
    hi = np.zeros((states, most), dtype=np.int64)
    logs = np.full((states, most, width), -np.inf)
    tiny = np.finfo(transition.dtype).tiny
    for j, r in enumerate(runs):
        for b, (x, y) in enumerate(r):
            lo[j, b], hi[j, b] = x, y
            logs[j, b, : y - x] = np.log(transition[x:y, j] + tiny)
    return lo, hi, logs


_BAND_CACHE: dict[Any, tuple[np.ndarray, np.ndarray, np.ndarray]] = {}


def _viterbi_banded(prob: np.ndarray, transition: np.ndarray, *, p_init: np.ndarray | None = None) -> np.ndarray:
    prob = np.asarray(prob)
    transition = np.asarray(transition)
    states = transition.shape[0]
    key = (states, transition.dtype.str, hash(transition.tobytes()))
    with _LOCK:
        bands = _BAND_CACHE.get(key)
    if bands is None:
        bands = _bands(transition)
        with _LOCK:
            if len(_BAND_CACHE) > 12:
                _BAND_CACHE.clear()
            _BAND_CACHE[key] = bands
    tiny = np.finfo(prob.dtype).tiny
    init = np.ones(states) / states if p_init is None else np.asarray(p_init)
    log_init = np.log(init + np.finfo(init.dtype).tiny)
    flat = prob.reshape((-1,) + prob.shape[-2:])
    run = _decoder()
    out = np.stack([
        run(np.ascontiguousarray(np.log(ch.T + tiny), dtype=np.float64), log_init.astype(np.float64), *bands,
            float(np.log(np.finfo(transition.dtype).tiny)))
        for ch in flat
    ])
    return out.reshape(prob.shape[:-2] + (prob.shape[-1],)).astype(np.uint16)


@functools.lru_cache(maxsize=1)
def _pyin_with_fast_decoder() -> Any:
    import librosa

    original = inspect.unwrap(librosa.pyin)
    scope = dict(original.__globals__)
    sequence = scope["sequence"]
    if "viterbi" not in original.__code__.co_names or not hasattr(sequence, "viterbi"):
        raise RuntimeError("librosa.pyin has changed")
    stand_in = types.SimpleNamespace(**{n: getattr(sequence, n) for n in dir(sequence) if not n.startswith("__")})
    stand_in.viterbi = _viterbi_banded
    scope["sequence"] = stand_in
    fast = types.FunctionType(original.__code__, scope, "pyin", original.__defaults__, original.__closure__)
    fast.__kwdefaults__ = dict(original.__kwdefaults__ or {})
    return fast


def pyin(y: np.ndarray, **kwargs: Any) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """``librosa.pyin`` (same arguments, same result)."""
    try:
        return _pyin_with_fast_decoder()(y, **kwargs)
    except Exception:
        import librosa

        return librosa.pyin(y, **kwargs)


__all__ = ["pyin"]
