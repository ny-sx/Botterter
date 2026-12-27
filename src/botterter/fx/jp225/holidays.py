"""Days on which the Tokyo stock exchange is closed (2016-2030), by the rules of Japan's holiday law: MT5's calendar has no
Japanese holidays. JP225 CFDs trade on through them with a thin market."""
from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache

FIRST, LAST = 2016, 2030


def _monday(y: int, m: int, n: int) -> date:
    d = date(y, m, 1)
    return d + timedelta(days=(7 - d.weekday()) % 7 + 7 * (n - 1))


def _equinox(y: int, base: float) -> int:
    return int(base + 0.242194 * (y - 1980) - (y - 1980) // 4)


@lru_cache(maxsize=None)
def national_holidays(y: int) -> frozenset[date]:
    if not FIRST <= y <= LAST:
        raise ValueError(f"no holiday table for {y}")
    h = {date(y, 1, 1), _monday(y, 1, 2), date(y, 2, 11), date(y, 3, _equinox(y, 20.8431)), date(y, 4, 29), date(y, 5, 3),
         date(y, 5, 4), date(y, 5, 5), _monday(y, 9, 3), date(y, 9, _equinox(y, 23.2488)), date(y, 11, 3),
         date(y, 11, 23)}
    if y >= 2020:
        h.add(date(y, 2, 23))
    elif y <= 2018:
        h.add(date(y, 12, 23))
    else:                                              # 2019: the new emperor
        h |= {date(y, 5, 1), date(y, 10, 22)}
    # the Olympic years moved the sea, sports and mountain days
    h |= {2020: {date(2020, 7, 23), date(2020, 7, 24), date(2020, 8, 10)},
          2021: {date(2021, 7, 22), date(2021, 7, 23), date(2021, 8, 8)}}.get(
              y, {_monday(y, 7, 3), _monday(y, 10, 2), date(y, 8, 11)})
    for d in sorted(h):                                # a holiday on a Sunday: the next day that is none
        if d.weekday() == 6:
            while d in h:
                d += timedelta(days=1)
            h.add(d)
    h |= {d + timedelta(days=1) for d in h if d + timedelta(days=2) in h and d + timedelta(days=1) not in h
          and (d + timedelta(days=1)).weekday() != 6}  # a day between two holidays
    return frozenset(h)


def tse_open(d: date) -> bool:
    if d.weekday() >= 5 or (d.month, d.day) in ((1, 1), (1, 2), (1, 3), (12, 31)):
        return False
    return d not in national_holidays(d.year)
