# Transaction-cost analysis (measured fills vs the cost model)

- updated 2026-12-26 20:38; one-way cost = slippage vs mid + fee, notional-weighted; model = half the gate's round-trip cost for the coin's current volume tier

## paper

all: 609 fills, $5,304; measured +3.68 bps vs model 12.50 bps one-way

| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |
|---|---|---|---|---|---|---|---|---|
| xs_volume_shock_follow | FIL | 18 | 233 | -0.23 | 3.92 | +3.69 | 12.50 | 0.29 |
| xs_volume_shock_follow | ZETA | 12 | 145 | +3.10 | 4.21 | +7.31 | 12.50 | 0.59 |
| xs_volume_shock_follow | INIT | 22 | 144 | -2.42 | 2.46 | +0.04 | 12.50 | 0.00 |
| xs_volume_shock_follow | XPL | 21 | 138 | -0.38 | 2.26 | +1.88 | 12.50 | 0.15 |
| xs_volume_shock_follow | TRUMP | 15 | 120 | -0.81 | 1.59 | +0.78 | 12.50 | 0.06 |
| xs_volume_shock_follow | ALGO | 18 | 119 | -0.21 | 2.48 | +2.27 | 12.50 | 0.18 |
| xs_volume_shock_follow | ASTER | 16 | 118 | -0.21 | 2.42 | +2.21 | 12.50 | 0.18 |
| xs_volume_shock_follow | LTC | 18 | 118 | -0.16 | 2.44 | +2.28 | 12.50 | 0.18 |
| xs_volume_shock_follow | INJ | 16 | 116 | -0.48 | 1.86 | +1.38 | 12.50 | 0.11 |
| xs_volume_shock_follow | STRK | 17 | 116 | -1.13 | 1.68 | +0.54 | 12.50 | 0.04 |
| xs_volume_shock_follow | PONS | 15 | 113 | -0.85 | 2.19 | +1.33 | 12.50 | 0.11 |
| xs_volume_shock_follow | MEME | 10 | 112 | -2.73 | 2.65 | -0.08 | 12.50 | -0.01 |
| xs_volume_shock_follow | MON | 15 | 105 | -0.32 | 2.69 | +2.37 | 12.50 | 0.19 |
| xs_volume_shock_follow | ENA | 18 | 105 | -0.35 | 2.18 | +1.83 | 12.50 | 0.15 |
| xs_volume_shock_follow | LIT | 13 | 102 | -0.28 | 3.01 | +2.73 | 12.50 | 0.22 |
| xs_volume_shock_follow | BCH | 8 | 101 | +0.34 | 3.69 | +4.02 | 12.50 | 0.32 |
| xs_volume_shock_follow | APE | 11 | 97 | -1.78 | 2.18 | +0.40 | 12.50 | 0.03 |
| xs_volume_shock_follow | AAVE | 15 | 95 | -0.09 | 2.12 | +2.03 | 12.50 | 0.16 |
| xs_volume_shock_follow | VVV | 12 | 95 | -0.56 | 2.11 | +1.55 | 12.50 | 0.12 |
| xs_volume_shock_follow | TIA | 11 | 92 | +0.61 | 3.67 | +4.28 | 12.50 | 0.34 |
| xs_volume_shock_follow | XLM | 10 | 91 | +0.01 | 3.00 | +3.01 | 12.50 | 0.24 |
| xs_volume_shock_follow | UNI | 12 | 87 | +0.27 | 3.09 | +3.36 | 12.50 | 0.27 |
| xs_volume_shock_follow | WLFI | 17 | 83 | -0.74 | 2.04 | +1.30 | 12.50 | 0.10 |
| xs_volume_shock_follow | ZEC | 8 | 81 | -0.35 | 2.11 | +1.76 | 12.50 | 0.14 |
| xs_volume_shock_follow | WLD | 12 | 74 | -0.39 | 2.48 | +2.09 | 12.50 | 0.17 |
| xs_volume_shock_follow | HBAR | 9 | 73 | -0.10 | 3.40 | +3.30 | 12.50 | 0.26 |
| xs_volume_shock_follow | ONDO | 10 | 70 | -0.48 | 2.81 | +2.34 | 12.50 | 0.19 |
| xs_volume_shock_follow | XMR | 8 | 69 | -0.58 | 1.84 | +1.26 | 12.50 | 0.10 |
| xs_volume_shock_follow | FET | 10 | 64 | -0.11 | 2.64 | +2.54 | 12.50 | 0.20 |
| xs_volume_shock_follow | TAO | 10 | 64 | -0.15 | 2.89 | +2.74 | 12.50 | 0.22 |
| xs_volume_shock_follow | PUMP | 10 | 63 | +0.11 | 3.10 | +3.22 | 12.50 | 0.26 |
| xs_volume_shock_follow | FARTCOIN | 8 | 56 | +0.58 | 3.71 | +4.29 | 12.50 | 0.34 |
| xs_volume_shock_follow | HYPE | 8 | 53 | -0.08 | 1.50 | +1.42 | 12.50 | 0.11 |
| xs_volume_shock_follow | kPEPE | 7 | 52 | -1.03 | 1.83 | +0.80 | 12.50 | 0.06 |
| xs_volume_shock_follow | PAXG | 7 | 50 | +0.07 | 3.72 | +3.79 | 12.50 | 0.30 |
| xs_volume_shock_follow | USELESS | 9 | 50 | +0.82 | 3.44 | +4.25 | 12.50 | 0.34 |
| xs_volume_shock_follow | TRX | 6 | 47 | -0.21 | 2.38 | +2.16 | 12.50 | 0.17 |
| xs_volume_shock_follow | NEAR | 7 | 47 | -0.28 | 1.60 | +1.31 | 12.50 | 0.10 |
| xs_volume_shock_follow | DOGE | 6 | 46 | +0.00 | 2.40 | +2.40 | 12.50 | 0.19 |
| xs_volume_shock_follow | BTC | 6 | 44 | +0.07 | 4.04 | +4.12 | 12.50 | 0.33 |
| xs_volume_shock_follow | BNB | 6 | 40 | -0.05 | 2.40 | +2.35 | 12.50 | 0.19 |
| xs_volume_shock_follow | PENGU | 4 | 37 | +0.98 | 3.95 | +4.93 | 12.50 | 0.39 |
| xs_volume_shock_follow | GRAM | 5 | 35 | -0.12 | 2.94 | +2.82 | 12.50 | 0.23 |
| xs_volume_shock_follow | DOT | 4 | 33 | -0.06 | 3.63 | +3.57 | 12.50 | 0.29 |
| xs_volume_shock_follow | ZRO | 6 | 32 | -0.59 | 2.34 | +1.76 | 12.50 | 0.14 |
| xs_volume_shock_follow | NOT | 4 | 32 | +9.34 | 3.76 | +13.11 | 12.50 | 1.05 |
| xs_volume_shock_follow | ETC | 5 | 32 | +0.27 | 3.71 | +3.98 | 12.50 | 0.32 |
| xs_volume_shock_follow | OP | 5 | 31 | -0.06 | 3.39 | +3.34 | 12.50 | 0.27 |
| xs_volume_shock_follow | ARB | 5 | 31 | -0.33 | 2.26 | +1.94 | 12.50 | 0.15 |
| xs_volume_shock_follow | CFX | 4 | 31 | +2.10 | 4.50 | +6.60 | 12.50 | 0.53 |
| xs_volume_shock_follow | AZTEC | 4 | 29 | +7.65 | 4.50 | +12.15 | 12.50 | 0.97 |
| xs_volume_shock_follow | ADA | 3 | 28 | -0.30 | 2.24 | +1.94 | 12.50 | 0.16 |
| xs_volume_shock_follow | UMA | 3 | 27 | +2.06 | 4.50 | +6.56 | 12.50 | 0.53 |
| xs_volume_shock_follow | kSHIB | 2 | 27 | +1.55 | 4.50 | +6.05 | 12.50 | 0.48 |
| xs_reversal_3d | STX | 1 | 26 | +4.28 | 4.50 | +8.78 | 12.50 | 0.70 |
| xs_reversal_3d | SOPH | 1 | 26 | +8.42 | 4.50 | +12.92 | 12.50 | 1.03 |
| xs_reversal_3d | EIGEN | 1 | 26 | +7.09 | 4.50 | +11.59 | 12.50 | 0.93 |
| xs_reversal_3d | RUNE | 1 | 26 | +9.88 | 4.50 | +14.38 | 12.50 | 1.15 |
| xs_reversal_3d | STRK | 1 | 26 | +0.78 | 4.50 | +5.28 | 12.50 | 0.42 |
| xs_reversal_3d | FOGO | 1 | 26 | +4.45 | 4.50 | +8.95 | 12.50 | 0.72 |

## live

(no fills)

