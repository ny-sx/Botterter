# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-17 20:34; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 378 fills, $3,607; measured +4.28 bps vs model 10.34 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 11 | 166 | +0.41 | 4.23 | +4.64 | 12.50 | 0.37 |
| xs_volume_shock_follow | ZETA | 8 | 89 | +3.03 | 4.03 | +7.06 | 12.50 | 0.56 |
| xs_volume_shock_follow | INIT | 15 | 88 | -3.25 | 2.29 | -0.95 | 8.50 | -0.11 |
| xs_volume_shock_follow | TRUMP | 10 | 85 | -0.86 | 1.62 | +0.77 | 7.50 | 0.10 |
| xs_volume_shock_follow | MEME | 7 | 80 | +0.68 | 3.01 | +3.69 | 12.50 | 0.29 |
| xs_volume_shock_follow | STRK | 12 | 77 | -1.11 | 1.77 | +0.65 | 8.50 | 0.08 |
| xs_volume_shock_follow | ALGO | 12 | 76 | -0.33 | 2.32 | +1.99 | 8.50 | 0.23 |
| xs_volume_shock_follow | XPL | 13 | 73 | -0.20 | 2.33 | +2.13 | 8.50 | 0.25 |
| xs_volume_shock_follow | BCH | 5 | 70 | +0.12 | 3.66 | +3.78 | 12.50 | 0.30 |
| xs_volume_shock_follow | ASTER | 9 | 70 | -0.38 | 2.08 | +1.70 | 12.50 | 0.14 |
| xs_volume_shock_follow | INJ | 9 | 68 | -0.23 | 1.98 | +1.76 | 12.50 | 0.14 |
| xs_volume_shock_follow | APE | 7 | 68 | -2.61 | 2.11 | -0.50 | 12.50 | -0.04 |
| xs_volume_shock_follow | LTC | 10 | 68 | -0.15 | 2.47 | +2.33 | 7.50 | 0.31 |
| xs_volume_shock_follow | TIA | 8 | 67 | +0.42 | 3.36 | +3.78 | 12.50 | 0.30 |
| xs_volume_shock_follow | AAVE | 10 | 64 | -0.08 | 2.10 | +2.01 | 7.50 | 0.27 |
| xs_volume_shock_follow | LIT | 8 | 64 | -0.14 | 3.23 | +3.09 | 7.50 | 0.41 |
| xs_volume_shock_follow | WLFI | 10 | 61 | -0.84 | 1.84 | +1.00 | 8.50 | 0.12 |
| xs_volume_shock_follow | XLM | 6 | 61 | -0.11 | 2.59 | +2.48 | 12.50 | 0.20 |
| xs_volume_shock_follow | MON | 8 | 61 | -0.70 | 2.18 | +1.48 | 12.50 | 0.12 |
| xs_volume_shock_follow | PONS | 10 | 60 | -0.20 | 2.78 | +2.58 | 8.50 | 0.30 |
| xs_volume_shock_follow | HBAR | 7 | 58 | -0.03 | 3.89 | +3.87 | 12.50 | 0.31 |
| xs_volume_shock_follow | VVV | 8 | 58 | -0.49 | 2.14 | +1.64 | 7.50 | 0.22 |
| xs_volume_shock_follow | XMR | 7 | 54 | -0.71 | 1.94 | +1.23 | 7.50 | 0.16 |
| xs_volume_shock_follow | ENA | 9 | 50 | -0.29 | 1.85 | +1.56 | 7.50 | 0.21 |
| xs_volume_shock_follow | UNI | 6 | 48 | -0.15 | 1.96 | +1.81 | 8.50 | 0.21 |
| xs_volume_shock_follow | PUMP | 7 | 40 | -0.17 | 2.87 | +2.69 | 7.50 | 0.36 |
| xs_volume_shock_follow | TRX | 5 | 39 | -0.29 | 1.96 | +1.66 | 12.50 | 0.13 |
| xs_volume_shock_follow | DOGE | 5 | 38 | -0.06 | 1.97 | +1.92 | 8.50 | 0.23 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | kPEPE | 5 | 36 | -0.94 | 1.97 | +1.03 | 8.50 | 0.12 |
| xs_volume_shock_follow | ONDO | 5 | 36 | -0.11 | 3.35 | +3.24 | 12.50 | 0.26 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | BTC | 4 | 35 | +0.07 | 4.03 | +4.11 | 5.50 | 0.75 |
| xs_volume_shock_follow | TAO | 4 | 35 | -0.08 | 3.21 | +3.12 | 8.50 | 0.37 |
| xs_volume_shock_follow | FET | 5 | 32 | +0.73 | 3.82 | +4.55 | 12.50 | 0.36 |
| xs_volume_shock_follow | ETC | 4 | 31 | +0.22 | 3.68 | +3.91 | 12.50 | 0.31 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | PAXG | 4 | 29 | +0.01 | 3.14 | +3.16 | 12.50 | 0.25 |
| xs_volume_shock_follow | HYPE | 4 | 28 | -0.08 | 1.50 | +1.42 | 5.50 | 0.26 |
| xs_volume_shock_follow | kSHIB | 2 | 27 | +1.55 | 4.50 | +6.05 | 12.50 | 0.48 |
| xs_reversal_3d | STX | 1 | 26 | +4.28 | 4.50 | +8.78 | 12.50 | 0.70 |
| xs_reversal_3d | SOPH | 1 | 26 | +8.42 | 4.50 | +12.92 | 12.50 | 1.03 |
| xs_reversal_3d | EIGEN | 1 | 26 | +7.09 | 4.50 | +11.59 | 12.50 | 0.93 |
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
| xs_reversal_3d | FARTCOIN | 1 | 26 | +0.86 | 4.50 | +5.36 | 7.50 | 0.71 |
| xs_reversal_3d | WLFI | 1 | 26 | +0.67 | 4.50 | +5.17 | 8.50 | 0.61 |
| xs_reversal_3d | ZRO | 1 | 26 | +0.42 | 4.50 | +4.92 | 8.50 | 0.58 |

## live

(no fills)

