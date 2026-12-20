# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-20 20:36; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 491 fills, $4,434; measured +4.01 bps vs model 10.32 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 15 | 206 | -0.28 | 3.84 | +3.56 | 12.50 | 0.29 |
| xs_volume_shock_follow | ZETA | 12 | 145 | +3.10 | 4.21 | +7.31 | 12.50 | 0.59 |
| xs_volume_shock_follow | INIT | 19 | 113 | -2.71 | 2.46 | -0.25 | 7.50 | -0.03 |
| xs_volume_shock_follow | XPL | 17 | 112 | -0.49 | 2.04 | +1.56 | 8.50 | 0.18 |
| xs_volume_shock_follow | ALGO | 15 | 107 | -0.10 | 2.51 | +2.41 | 8.50 | 0.28 |
| xs_volume_shock_follow | TRUMP | 12 | 98 | -0.87 | 1.61 | +0.74 | 8.50 | 0.09 |
| xs_volume_shock_follow | ASTER | 13 | 96 | -0.31 | 2.18 | +1.87 | 12.50 | 0.15 |
| xs_volume_shock_follow | LTC | 15 | 95 | -0.17 | 2.23 | +2.06 | 8.50 | 0.24 |
| xs_volume_shock_follow | INJ | 13 | 95 | -0.39 | 1.94 | +1.56 | 12.50 | 0.12 |
| xs_volume_shock_follow | STRK | 14 | 93 | -1.12 | 1.72 | +0.60 | 8.50 | 0.07 |
| xs_volume_shock_follow | PONS | 12 | 89 | -0.61 | 2.37 | +1.76 | 8.50 | 0.21 |
| xs_volume_shock_follow | AAVE | 14 | 88 | -0.12 | 1.93 | +1.82 | 8.50 | 0.21 |
| xs_volume_shock_follow | LIT | 11 | 88 | -0.33 | 3.03 | +2.70 | 8.50 | 0.32 |
| xs_volume_shock_follow | APE | 9 | 82 | -2.34 | 2.01 | -0.33 | 12.50 | -0.03 |
| xs_volume_shock_follow | MEME | 8 | 81 | +0.93 | 3.04 | +3.97 | 12.50 | 0.32 |
| xs_volume_shock_follow | ENA | 14 | 80 | -0.33 | 2.10 | +1.76 | 7.50 | 0.23 |
| xs_volume_shock_follow | BCH | 6 | 77 | +0.18 | 3.74 | +3.92 | 12.50 | 0.31 |
| xs_volume_shock_follow | TIA | 9 | 76 | +0.55 | 3.50 | +4.05 | 12.50 | 0.32 |
| xs_volume_shock_follow | UNI | 10 | 72 | +0.25 | 2.80 | +3.05 | 8.50 | 0.36 |
| xs_volume_shock_follow | WLFI | 13 | 71 | -0.90 | 1.79 | +0.89 | 8.50 | 0.11 |
| xs_volume_shock_follow | MON | 11 | 69 | -0.89 | 2.11 | +1.22 | 8.50 | 0.14 |
| xs_volume_shock_follow | XLM | 7 | 68 | -0.14 | 2.48 | +2.34 | 12.50 | 0.19 |
| xs_volume_shock_follow | HBAR | 8 | 66 | -0.07 | 3.62 | +3.55 | 12.50 | 0.28 |
| xs_volume_shock_follow | VVV | 9 | 65 | -0.58 | 2.07 | +1.49 | 7.50 | 0.20 |
| xs_volume_shock_follow | PUMP | 9 | 55 | +0.38 | 3.31 | +3.69 | 8.50 | 0.43 |
| xs_volume_shock_follow | XMR | 7 | 54 | -0.71 | 1.94 | +1.23 | 7.50 | 0.16 |
| xs_volume_shock_follow | ONDO | 7 | 52 | -0.11 | 3.26 | +3.16 | 12.50 | 0.25 |
| xs_volume_shock_follow | WLD | 7 | 49 | -0.60 | 2.08 | +1.48 | 8.50 | 0.17 |
| xs_volume_shock_follow | TRX | 6 | 47 | -0.21 | 2.38 | +2.16 | 12.50 | 0.17 |
| xs_volume_shock_follow | FET | 7 | 47 | +0.19 | 3.07 | +3.26 | 8.50 | 0.38 |
| xs_volume_shock_follow | TAO | 7 | 46 | -0.19 | 2.92 | +2.73 | 8.50 | 0.32 |
| xs_volume_shock_follow | kPEPE | 6 | 44 | -0.99 | 1.89 | +0.89 | 8.50 | 0.11 |
| xs_volume_shock_follow | HYPE | 6 | 43 | -0.08 | 1.50 | +1.42 | 5.50 | 0.26 |
| xs_volume_shock_follow | PAXG | 6 | 42 | +0.05 | 3.58 | +3.64 | 12.50 | 0.29 |
| xs_volume_shock_follow | FARTCOIN | 6 | 41 | +0.99 | 4.02 | +5.01 | 12.50 | 0.40 |
| xs_volume_shock_follow | DOGE | 5 | 38 | -0.06 | 1.97 | +1.92 | 8.50 | 0.23 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | BTC | 4 | 35 | +0.07 | 4.03 | +4.11 | 5.50 | 0.75 |
| xs_volume_shock_follow | BNB | 5 | 32 | -0.03 | 2.62 | +2.59 | 8.50 | 0.31 |
| xs_volume_shock_follow | ARB | 5 | 31 | -0.33 | 2.26 | +1.94 | 8.50 | 0.23 |
| xs_volume_shock_follow | ETC | 4 | 31 | +0.22 | 3.68 | +3.91 | 12.50 | 0.31 |
| xs_volume_shock_follow | CFX | 4 | 31 | +2.10 | 4.50 | +6.60 | 12.50 | 0.53 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | ADA | 3 | 28 | -0.30 | 2.24 | +1.94 | 8.50 | 0.23 |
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

## live

(no fills)

