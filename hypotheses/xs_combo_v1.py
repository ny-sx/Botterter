r"""Composite v1: equal-weight composite of the weak cross-sectional hypotheses (combination family, linear).

Human decision 2026-12-16 (survey proposal #1, wiki/sources/global_survey_2026-12-16.md, wiki/methods/ml_discovery.md):
weak signals (explore t ~ 2-3) die one at a time; one pre-registered composite of them is confirmed ONCE as ONE trial.

Members (pinned below) are exactly what discovery/combo.py `members_by_rule("2026-12-16", 2.0)` admits: every cross
hypothesis file with CONFIRM and a MECHANISM, explored at its current version before 2026-12-16 00:00 UTC, with
explore t_day >= 2 at its pre-registered (horizon, side), minus files whose newest-year result was already seen
(xs_spot_led_momentum: confirmation #1 failed; xs_volume_shock_follow: gated). The threshold 2 was taken from the
handoff's example before any composite result existed; the member list was looked at once when the rule was fixed
(2026-12-16), nothing of the hidden newest year was seen. All five pre-registered 7 days, follow.

Score: each member's score -> cross-sectional percentile rank - 0.5, times its side's sign, averaged with equal
weights (no fitted weight); a coin needs scores from at least 3 of the 5 members. Long the top 20 %, short the bottom
20 % of ranked coins, equal weight, 7-day hold.

Who pays: the union of the members' counterparties - late buyers of faded attention bursts (attention / participation
shock), traders who under-react to smooth, continuous information flow (frog in the pan), longs who keep paying funding
in names that do not deliver (funding stubborn), and supply overhang from young listings' unlocks and early holders.
Combining them diversifies the idiosyncratic noise of each one (avg member correlation is what decides the gain).
"""
NAME = "xs_combo_v1"
KIND = "cross"
FAMILY = "ml"               # combination family (composites and ML combiners)
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31            # the members' longest warmup
CONFIRM = {"horizon": 10080, "side": "follow"}
MEMBER_RULE = {"cutoff": "2026-12-16", "t_min": 2.0}
MEMBERS = {
    "xs_attention_composite": {"version": "0a870187f4da1f3b", "side": "follow"},
    "xs_frog_in_pan": {"version": "80b88965d71d6e10", "side": "follow"},
    "xs_funding_stubborn": {"version": "787b91d0ada9586b", "side": "follow"},
    "xs_participation_shock": {"version": "ed4dbec6ad57bba4", "side": "follow"},
    "xs_young_supply_overhang": {"version": "d1fa462b0aba80b8", "side": "follow"},
}
MECHANISM = {
    "counterparty": "the members' counterparties: late attention buyers, under-reacting holders of smoothly trending "
                    "coins, longs paying persistent funding, early holders / unlock recipients of young listings",
    "why_they_lose": "each member's stated constraint (limited attention, disposition effect, leverage demand, "
                     "forced supply); the composite only averages them",
    "why_not_arbitraged": "each premium is small (t ~ 2-3 alone) and noisy at the size a fund needs; combining many "
                          "small weekly cross-sectional books on mid-cap perps is not worth a large desk's capacity",
    "cost_budget_bps": "weekly turnover ~1.2-1.5 x ~10 bps one-way HL taker = ~15 bps per 7 days; the members "
                       "explored at ~+60-105 bps net per 7 days each",
    "kill_rule": "confirmation e < 20 on the hidden year -> drop; live: paper significantly below the backtest, or "
                 "two consecutive negative quarters",
}


def scores(panel):
    from pathlib import Path

    from botterter.discovery.combo import composite

    return composite(panel, MEMBERS, Path(__file__).resolve().parents[1])
