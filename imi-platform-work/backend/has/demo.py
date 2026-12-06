"""The design's own made-up number maker (IMI website mock-up - DEMO COPY for Department, 6 Nov 2026: hash, rng), ported 1:1 so the seed
commands give the same made-up values the design gives for the same seed text. Made-up data only."""
import math


def _i32(x):
    x &= 0xFFFFFFFF
    return x - (1 << 32) if x & 0x80000000 else x


def _imul(a, b):
    return _i32((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF))


def _urs(x, n):
    return (x & 0xFFFFFFFF) >> n


def design_hash(s):
    """function hash(s){ let h = 2166136261; for (const c of s) { h ^= c.charCodeAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }"""
    h = 2166136261
    for c in s:
        h = _i32(h ^ (ord(c) & 0xFFFF))
        h = _imul(h, 16777619)
    return h & 0xFFFFFFFF


def design_rng(seed):
    """The design's rng(seed): a function giving numbers from 0 (inclusive) to 1 (exclusive)."""
    state = {"a": design_hash(seed)}

    def nxt():
        a = _i32(state["a"])
        a = _i32(a + 0x6D2B79F5)
        state["a"] = a
        t = _imul(a ^ _urs(a, 15), 1 | a)
        t = _i32(_i32(t + _imul(t ^ _urs(t, 7), 61 | t)) ^ t)
        return (_i32(t ^ _urs(t, 14)) & 0xFFFFFFFF) / 4294967296
    return nxt


def js_round(x):
    """Math.round: the nearest whole number, halves up."""
    return math.floor(x + 0.5)
