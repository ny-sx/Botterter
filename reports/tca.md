# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-18 20:35; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 424 fills, $3,897; measured +4.08 bps vs model 10.24 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 13 | 191 | -0.22 | 4.03 | +3.81 | 12.50 | 0.30 |
| xs_volume_shock_follow | ZETA | 10 | 98 | +3.01 | 4.08 | +7.08 | 12.50 | 0.57 |
| xs_volume_shock_follow | INIT | 16 | 94 | -3.21 | 2.24 | -0.96 | 8.50 | -0.11 |
| xs_volume_shock_follow | ALGO | 13 | 92 | -0.35 | 2.18 | +1.83 | 8.50 | 0.21 |
| xs_volume_shock_follow | TRUMP | 11 | 90 | -0.88 | 1.62 | +0.73 | 8.50 | 0.09 |
| xs_volume_shock_follow | STRK | 13 | 85 | -1.12 | 1.74 | +0.62 | 8.50 | 0.07 |
| xs_volume_shock_follow | XPL | 15 | 81 | -0.30 | 2.25 | +1.95 | 8.50 | 0.23 |
| xs_volume_shock_follow | ASTER | 11 | 80 | -0.42 | 2.00 | +1.58 | 12.50 | 0.13 |
| xs_volume_shock_follow | LIT | 10 | 80 | -0.16 | 3.17 | +3.02 | 8.50 | 0.36 |
| xs_volume_shock_follow | MEME | 7 | 80 | +0.68 | 3.01 | +3.69 | 12.50 | 0.29 |
| xs_volume_shock_follow | LTC | 12 | 77 | -0.17 | 2.40 | +2.23 | 8.50 | 0.26 |
| xs_volume_shock_follow | INJ | 11 | 76 | -0.27 | 2.05 | +1.79 | 12.50 | 0.14 |
| xs_volume_shock_follow | APE | 8 | 75 | -2.47 | 2.06 | -0.41 | 12.50 | -0.03 |
| xs_volume_shock_follow | PONS | 11 | 74 | -0.30 | 2.55 | +2.25 | 8.50 | 0.27 |
| xs_volume_shock_follow | AAVE | 12 | 72 | -0.09 | 2.03 | +1.94 | 8.50 | 0.23 |
| xs_volume_shock_follow | BCH | 5 | 70 | +0.12 | 3.66 | +3.78 | 12.50 | 0.30 |
| xs_volume_shock_follow | TIA | 8 | 67 | +0.42 | 3.36 | +3.78 | 12.50 | 0.30 |
| xs_volume_shock_follow | WLFI | 12 | 67 | -0.83 | 1.81 | +0.98 | 8.50 | 0.12 |
| xs_volume_shock_follow | VVV | 9 | 65 | -0.58 | 2.07 | +1.49 | 7.50 | 0.20 |
| xs_volume_shock_follow | MON | 9 | 62 | -0.73 | 2.17 | +1.43 | 8.50 | 0.17 |
| xs_volume_shock_follow | ENA | 11 | 61 | -0.39 | 1.79 | +1.40 | 7.50 | 0.19 |
| xs_volume_shock_follow | XLM | 6 | 61 | -0.11 | 2.59 | +2.48 | 12.50 | 0.20 |
| xs_volume_shock_follow | HBAR | 7 | 58 | -0.03 | 3.89 | +3.87 | 12.50 | 0.31 |
| xs_volume_shock_follow | UNI | 8 | 56 | -0.06 | 2.29 | +2.23 | 8.50 | 0.26 |
| xs_volume_shock_follow | XMR | 7 | 54 | -0.71 | 1.94 | +1.23 | 7.50 | 0.16 |
| xs_volume_shock_follow | PUMP | 8 | 47 | +0.15 | 3.11 | +3.26 | 7.50 | 0.43 |
| xs_volume_shock_follow | TRX | 5 | 39 | -0.29 | 1.96 | +1.66 | 12.50 | 0.13 |
| xs_volume_shock_follow | FET | 6 | 39 | +0.49 | 3.39 | +3.88 | 8.50 | 0.46 |
| xs_volume_shock_follow | DOGE | 5 | 38 | -0.06 | 1.97 | +1.92 | 8.50 | 0.23 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | TAO | 5 | 36 | -0.13 | 3.13 | +3.00 | 8.50 | 0.35 |
| xs_volume_shock_follow | kPEPE | 5 | 36 | -0.94 | 1.97 | +1.03 | 8.50 | 0.12 |
| xs_volume_shock_follow | ONDO | 5 | 36 | -0.11 | 3.35 | +3.24 | 12.50 | 0.26 |
| xs_volume_shock_follow | HYPE | 5 | 36 | -0.08 | 1.50 | +1.42 | 5.50 | 0.26 |
| xs_volume_shock_follow | PAXG | 5 | 35 | +0.04 | 3.39 | +3.43 | 12.50 | 0.27 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | BTC | 4 | 35 | +0.07 | 4.03 | +4.11 | 5.50 | 0.75 |
| xs_volume_shock_follow | FARTCOIN | 5 | 32 | +0.87 | 3.90 | +4.77 | 8.50 | 0.56 |
| xs_volume_shock_follow | ETC | 4 | 31 | +0.22 | 3.68 | +3.91 | 12.50 | 0.31 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | UMA | 3 | 27 | +2.06 | 4.50 | +6.56 | 12.50 | 0.53 |
| xs_volume_shock_follow | kSHIB | 2 | 27 | +1.55 | 4.50 | +6.05 | 12.50 | 0.48 |
| xs_reversal_3d | STX | 1 | 26 | +4.28 | 4.50 | +8.78 | 12.50 | 0.70 |
| xs_reversal_3d | SOPH | 1 | 26 | +8.42 | 4.50 | +12.92 | 12.50 | 1.03 |
| xs_reversal_3d | EIGEN | 1 | 26 | +7.09 | 4.50 | +11.59 | 8.50 | 1.36 |
| xs_reversal_3d | RUNE | 1 | 26 | +9.88 | 4.50 | +14.38 | 12.50 | 1.15 |
| xs_reversal_3d | STRK | 1 | 26 | +0.78 | 4.50 | +5.28 | 8.50 | 0.62 |
| xs_reversal_3d | FOGO | 1 | 26 | +4.45 | 4.50 | +8.95 | 12.50 | 0.72 |
| xs_reversal_3d | MNT | 1 | 26 | +7.30 | 4.50 | +11.80 | 12.50 | 0.94 |
| xs_reversal_3d | JTO | 1 | 26 | +4.73 | 4.50 | +9.23 | 12.50 | 0.74 |
| xs_reversal_3d | ZK | 1 | 26 | +3.31 | 4.50 | +7.81 | 12.50 | 0.62 |
| xs_reversal_3d | HBAR | 1 | 26 | +0.30 | 4.50 | +4.80 | 12.50 | 0.38 |
| xs_reversal_3d | TIA | 1 | 26 | +4.43 | 4.50 | +8.93 | 12.50 | 0.71 |
| xs_reversal_3d | STABLE | 1 | 26 | +4.07 | 4.50 | +8.57 | 12.50 | 0.69 |
| xs_reversal_3d | COMP | 1 | 26 | +24.66 | 4.50 | +29.16 | 12.50 | 2.33 |
| xs_reversal_3d | APE | 1 | 26 | +1.39 | 4.50 | +5.89 | 12.50 | 0.47 |
| xs_reversal_3d | XMR | 1 | 26 | +1.73 | 4.50 | +6.23 | 7.50 | 0.83 |
| xs_reversal_3d | ZEC | 1 | 26 | +0.98 | 4.50 | +5.48 | 5.50 | 1.00 |
| xs_reversal_3d | NEAR | 1 | 26 | +0.17 | 4.50 | +4.67 | 7.50 | 0.62 |
| xs_reversal_3d | FARTCOIN | 1 | 26 | +0.86 | 4.50 | +5.36 | 8.50 | 0.63 |

## live

(no fills)

