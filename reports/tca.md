# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-16 20:33; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 332 fills, $3,299; measured +4.39 bps vs model 10.18 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 10 | 151 | +0.44 | 4.20 | +4.64 | 12.50 | 0.37 |
| xs_volume_shock_follow | INIT | 14 | 84 | -3.34 | 2.33 | -1.01 | 8.50 | -0.12 |
| xs_volume_shock_follow | MEME | 6 | 77 | +0.15 | 2.95 | +3.10 | 12.50 | 0.25 |
| xs_volume_shock_follow | ALGO | 11 | 71 | -0.47 | 2.17 | +1.70 | 8.50 | 0.20 |
| xs_volume_shock_follow | TRUMP | 9 | 71 | -0.89 | 1.65 | +0.76 | 8.50 | 0.09 |
| xs_volume_shock_follow | BCH | 5 | 70 | +0.12 | 3.66 | +3.78 | 12.50 | 0.30 |
| xs_volume_shock_follow | STRK | 10 | 70 | -1.10 | 1.79 | +0.70 | 7.50 | 0.09 |
| xs_volume_shock_follow | ZETA | 6 | 67 | +2.48 | 3.88 | +6.36 | 12.50 | 0.51 |
| xs_volume_shock_follow | INJ | 8 | 67 | -0.24 | 1.94 | +1.70 | 12.50 | 0.14 |
| xs_volume_shock_follow | XPL | 12 | 65 | -0.25 | 2.09 | +1.84 | 8.50 | 0.22 |
| xs_volume_shock_follow | APE | 6 | 62 | -2.66 | 2.17 | -0.49 | 8.50 | -0.06 |
| xs_volume_shock_follow | ASTER | 7 | 62 | -0.35 | 2.07 | +1.73 | 12.50 | 0.14 |
| xs_volume_shock_follow | WLFI | 10 | 61 | -0.84 | 1.84 | +1.00 | 8.50 | 0.12 |
| xs_volume_shock_follow | MON | 8 | 61 | -0.70 | 2.18 | +1.48 | 8.50 | 0.17 |
| xs_volume_shock_follow | LTC | 9 | 59 | -0.15 | 2.61 | +2.46 | 7.50 | 0.33 |
| xs_volume_shock_follow | HBAR | 7 | 58 | -0.03 | 3.89 | +3.87 | 12.50 | 0.31 |
| xs_volume_shock_follow | TIA | 7 | 54 | +0.58 | 3.83 | +4.41 | 12.50 | 0.35 |
| xs_volume_shock_follow | PONS | 9 | 53 | -0.67 | 2.54 | +1.88 | 8.50 | 0.22 |
| xs_volume_shock_follow | XLM | 5 | 53 | -0.32 | 2.30 | +1.98 | 12.50 | 0.16 |
| xs_volume_shock_follow | AAVE | 8 | 52 | -0.02 | 2.24 | +2.22 | 8.50 | 0.26 |
| xs_volume_shock_follow | LIT | 6 | 49 | +0.00 | 3.37 | +3.37 | 7.50 | 0.45 |
| xs_volume_shock_follow | XMR | 6 | 48 | -0.76 | 1.99 | +1.23 | 7.50 | 0.16 |
| xs_volume_shock_follow | ENA | 7 | 46 | -0.28 | 1.88 | +1.60 | 7.50 | 0.21 |
| xs_volume_shock_follow | UNI | 5 | 41 | -0.15 | 2.04 | +1.89 | 8.50 | 0.22 |
| xs_volume_shock_follow | PUMP | 7 | 40 | -0.17 | 2.87 | +2.69 | 7.50 | 0.36 |
| xs_volume_shock_follow | VVV | 6 | 39 | -0.96 | 2.02 | +1.06 | 7.50 | 0.14 |
| xs_volume_shock_follow | DOGE | 5 | 38 | -0.06 | 1.97 | +1.92 | 7.50 | 0.26 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | kPEPE | 5 | 36 | -0.94 | 1.97 | +1.03 | 8.50 | 0.12 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | TRX | 4 | 32 | -0.32 | 2.07 | +1.75 | 12.50 | 0.14 |
| xs_volume_shock_follow | ONDO | 4 | 30 | +0.21 | 3.71 | +3.92 | 8.50 | 0.46 |
| xs_volume_shock_follow | BTC | 3 | 29 | +0.07 | 3.94 | +4.01 | 5.50 | 0.73 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | TAO | 3 | 27 | +0.15 | 3.65 | +3.79 | 8.50 | 0.45 |
| xs_volume_shock_follow | kSHIB | 2 | 27 | +1.55 | 4.50 | +6.05 | 12.50 | 0.48 |
| xs_reversal_3d | STX | 1 | 26 | +4.28 | 4.50 | +8.78 | 12.50 | 0.70 |
| xs_reversal_3d | SOPH | 1 | 26 | +8.42 | 4.50 | +12.92 | 12.50 | 1.03 |
| xs_reversal_3d | EIGEN | 1 | 26 | +7.09 | 4.50 | +11.59 | 12.50 | 0.93 |
| xs_reversal_3d | RUNE | 1 | 26 | +9.88 | 4.50 | +14.38 | 12.50 | 1.15 |
| xs_reversal_3d | STRK | 1 | 26 | +0.78 | 4.50 | +5.28 | 7.50 | 0.70 |
| xs_reversal_3d | FOGO | 1 | 26 | +4.45 | 4.50 | +8.95 | 12.50 | 0.72 |
| xs_reversal_3d | MNT | 1 | 26 | +7.30 | 4.50 | +11.80 | 12.50 | 0.94 |
| xs_reversal_3d | JTO | 1 | 26 | +4.73 | 4.50 | +9.23 | 12.50 | 0.74 |
| xs_reversal_3d | ZK | 1 | 26 | +3.31 | 4.50 | +7.81 | 12.50 | 0.62 |
| xs_reversal_3d | HBAR | 1 | 26 | +0.30 | 4.50 | +4.80 | 12.50 | 0.38 |
| xs_reversal_3d | TIA | 1 | 26 | +4.43 | 4.50 | +8.93 | 12.50 | 0.71 |
| xs_reversal_3d | STABLE | 1 | 26 | +4.07 | 4.50 | +8.57 | 12.50 | 0.69 |
| xs_reversal_3d | COMP | 1 | 26 | +24.66 | 4.50 | +29.16 | 12.50 | 2.33 |
| xs_reversal_3d | APE | 1 | 26 | +1.39 | 4.50 | +5.89 | 8.50 | 0.69 |
| xs_reversal_3d | XMR | 1 | 26 | +1.73 | 4.50 | +6.23 | 7.50 | 0.83 |
| xs_reversal_3d | ZEC | 1 | 26 | +0.98 | 4.50 | +5.48 | 5.50 | 1.00 |
| xs_reversal_3d | NEAR | 1 | 26 | +0.17 | 4.50 | +4.67 | 7.50 | 0.62 |
| xs_reversal_3d | FARTCOIN | 1 | 26 | +0.86 | 4.50 | +5.36 | 8.50 | 0.63 |
| xs_reversal_3d | WLFI | 1 | 26 | +0.67 | 4.50 | +5.17 | 8.50 | 0.61 |
| xs_reversal_3d | ZRO | 1 | 26 | +0.42 | 4.50 | +4.92 | 12.50 | 0.39 |
| xs_reversal_3d | XPL | 1 | 26 | +0.20 | 4.50 | +4.70 | 8.50 | 0.55 |
| xs_reversal_3d | VIRTUAL | 1 | 26 | +0.38 | 4.50 | +4.88 | 12.50 | 0.39 |
| xs_reversal_3d | BIGTIME | 1 | 26 | +1.24 | 4.50 | +5.74 | 12.50 | 0.46 |
| xs_reversal_3d | PAXG | 1 | 26 | +0.13 | 4.50 | +4.63 | 8.50 | 0.55 |

## live

(no fills)

