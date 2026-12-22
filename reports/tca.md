# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-22 20:37; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 561 fills, $4,954; measured +3.82 bps vs model 10.21 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 17 | 227 | -0.24 | 3.91 | +3.66 | 12.50 | 0.29 |
| xs_volume_shock_follow | ZETA | 12 | 145 | +3.10 | 4.21 | +7.31 | 12.50 | 0.59 |
| xs_volume_shock_follow | INIT | 21 | 135 | -3.11 | 2.31 | -0.80 | 7.50 | -0.11 |
| xs_volume_shock_follow | XPL | 19 | 129 | -0.43 | 2.16 | +1.73 | 8.50 | 0.20 |
| xs_volume_shock_follow | ALGO | 17 | 116 | -0.27 | 2.43 | +2.16 | 8.50 | 0.25 |
| xs_volume_shock_follow | INJ | 16 | 116 | -0.48 | 1.86 | +1.38 | 12.50 | 0.11 |
| xs_volume_shock_follow | TRUMP | 14 | 114 | -0.77 | 1.59 | +0.82 | 8.50 | 0.10 |
| xs_volume_shock_follow | ASTER | 15 | 110 | -0.25 | 2.28 | +2.03 | 12.50 | 0.16 |
| xs_volume_shock_follow | LTC | 17 | 109 | -0.13 | 2.52 | +2.39 | 8.50 | 0.28 |
| xs_volume_shock_follow | PONS | 14 | 105 | -0.80 | 2.24 | +1.44 | 8.50 | 0.17 |
| xs_volume_shock_follow | ENA | 17 | 98 | -0.35 | 2.23 | +1.88 | 7.50 | 0.25 |
| xs_volume_shock_follow | MON | 14 | 97 | -0.29 | 2.78 | +2.49 | 12.50 | 0.20 |
| xs_volume_shock_follow | AAVE | 15 | 95 | -0.09 | 2.12 | +2.03 | 8.50 | 0.24 |
| xs_volume_shock_follow | LIT | 12 | 95 | -0.29 | 3.14 | +2.85 | 8.50 | 0.34 |
| xs_volume_shock_follow | STRK | 15 | 95 | -1.12 | 1.72 | +0.60 | 7.50 | 0.08 |
| xs_volume_shock_follow | APE | 10 | 89 | -2.32 | 1.97 | -0.35 | 12.50 | -0.03 |
| xs_volume_shock_follow | VVV | 11 | 88 | -0.75 | 1.92 | +1.16 | 7.50 | 0.16 |
| xs_volume_shock_follow | BCH | 7 | 85 | +0.09 | 3.53 | +3.62 | 12.50 | 0.29 |
| xs_volume_shock_follow | TIA | 10 | 84 | +0.52 | 3.59 | +4.11 | 12.50 | 0.33 |
| xs_volume_shock_follow | XLM | 9 | 82 | -0.04 | 2.84 | +2.81 | 12.50 | 0.22 |
| xs_volume_shock_follow | MEME | 8 | 81 | +0.93 | 3.04 | +3.97 | 12.50 | 0.32 |
| xs_volume_shock_follow | UNI | 11 | 79 | +0.28 | 2.95 | +3.23 | 8.50 | 0.38 |
| xs_volume_shock_follow | WLFI | 15 | 77 | -0.75 | 2.03 | +1.28 | 8.50 | 0.15 |
| xs_volume_shock_follow | HBAR | 8 | 66 | -0.07 | 3.62 | +3.55 | 12.50 | 0.28 |
| xs_volume_shock_follow | ONDO | 9 | 64 | -0.49 | 2.93 | +2.44 | 5.50 | 0.44 |
| xs_volume_shock_follow | FET | 9 | 63 | -0.07 | 2.67 | +2.59 | 8.50 | 0.31 |
| xs_volume_shock_follow | WLD | 10 | 59 | -0.55 | 1.98 | +1.44 | 7.50 | 0.19 |
| xs_volume_shock_follow | TAO | 9 | 56 | -0.12 | 3.09 | +2.97 | 8.50 | 0.35 |
| xs_volume_shock_follow | PUMP | 9 | 55 | +0.38 | 3.31 | +3.69 | 8.50 | 0.43 |
| xs_volume_shock_follow | XMR | 7 | 54 | -0.71 | 1.94 | +1.23 | 7.50 | 0.16 |
| xs_volume_shock_follow | HYPE | 7 | 51 | -0.08 | 1.50 | +1.42 | 5.50 | 0.26 |
| xs_volume_shock_follow | ZEC | 6 | 50 | -0.05 | 2.49 | +2.44 | 5.50 | 0.44 |
| xs_volume_shock_follow | FARTCOIN | 7 | 48 | +1.07 | 4.09 | +5.16 | 12.50 | 0.41 |
| xs_volume_shock_follow | TRX | 6 | 47 | -0.21 | 2.38 | +2.16 | 12.50 | 0.17 |
| xs_volume_shock_follow | NEAR | 5 | 44 | -0.30 | 1.50 | +1.20 | 7.50 | 0.16 |
| xs_volume_shock_follow | kPEPE | 6 | 44 | -0.99 | 1.89 | +0.89 | 8.50 | 0.11 |
| xs_volume_shock_follow | BTC | 5 | 43 | +0.08 | 4.12 | +4.20 | 5.50 | 0.76 |
| xs_volume_shock_follow | PAXG | 6 | 42 | +0.05 | 3.58 | +3.64 | 12.50 | 0.29 |
| xs_volume_shock_follow | USELESS | 7 | 40 | +1.62 | 3.79 | +5.42 | 8.50 | 0.64 |
| xs_volume_shock_follow | BNB | 6 | 40 | -0.05 | 2.40 | +2.35 | 8.50 | 0.28 |
| xs_volume_shock_follow | DOGE | 5 | 38 | -0.06 | 1.97 | +1.92 | 8.50 | 0.23 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | DOT | 4 | 33 | -0.06 | 3.63 | +3.57 | 12.50 | 0.29 |
| xs_volume_shock_follow | ZRO | 6 | 32 | -0.59 | 2.34 | +1.76 | 12.50 | 0.14 |
| xs_volume_shock_follow | NOT | 4 | 32 | +9.34 | 3.76 | +13.11 | 12.50 | 1.05 |
| xs_volume_shock_follow | ETC | 5 | 32 | +0.27 | 3.71 | +3.98 | 12.50 | 0.32 |
| xs_volume_shock_follow | ARB | 5 | 31 | -0.33 | 2.26 | +1.94 | 12.50 | 0.15 |
| xs_volume_shock_follow | CFX | 4 | 31 | +2.10 | 4.50 | +6.60 | 12.50 | 0.53 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | ADA | 3 | 28 | -0.30 | 2.24 | +1.94 | 8.50 | 0.23 |
| xs_volume_shock_follow | UMA | 3 | 27 | +2.06 | 4.50 | +6.56 | 12.50 | 0.53 |
| xs_volume_shock_follow | kSHIB | 2 | 27 | +1.55 | 4.50 | +6.05 | 12.50 | 0.48 |
| xs_reversal_3d | STX | 1 | 26 | +4.28 | 4.50 | +8.78 | 12.50 | 0.70 |
| xs_reversal_3d | SOPH | 1 | 26 | +8.42 | 4.50 | +12.92 | 12.50 | 1.03 |
| xs_reversal_3d | EIGEN | 1 | 26 | +7.09 | 4.50 | +11.59 | 12.50 | 0.93 |
| xs_reversal_3d | RUNE | 1 | 26 | +9.88 | 4.50 | +14.38 | 12.50 | 1.15 |
| xs_reversal_3d | STRK | 1 | 26 | +0.78 | 4.50 | +5.28 | 7.50 | 0.70 |
| xs_reversal_3d | FOGO | 1 | 26 | +4.45 | 4.50 | +8.95 | 12.50 | 0.72 |
| xs_reversal_3d | MNT | 1 | 26 | +7.30 | 4.50 | +11.80 | 12.50 | 0.94 |

## live

(no fills)

