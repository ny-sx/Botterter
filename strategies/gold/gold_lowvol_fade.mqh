/* botterter-gold
NAME: gold_lowvol_fade
TIMEFRAME: M5
FAMILY: gold_reversion
RATIONALE: >
  Fade of a 2.5-sigma Bollinger stretch, only while volatility is below its usual level. Classic method: in a quiet
  market (no expansion under way) a close far outside the band is mostly noise and reverts towards the mean; the
  same fade during an expansion is run over. It is the mirror of the lane's volatility-switched breakouts
  (gold_level_break_hv / _vol win only when M5 volatility is high): when the ATR is low, fade instead of follow. Why
  GOLD, and why only now: gold's M5 range in 2026 is about 22 spreads (8 in 2024, 15 in 2025), so a 1.5-ATR scalp
  pays a small share of cost, and the quiet stretches of the high-volatility regime are still wide enough to fade.
  Python (research/gold_screen_20261222b.py, c.py, d.py; XM GOLD# M1 2024-01 .. 2026-09-22, entry at the next M1
  open, bar spread + 0.05, US release windows out), BB(20, 2.5), ATR(14) / mean true range of 288 M5 bars < 0.9,
  stop 1.5 ATR, target 1.5 ATR, 60 minutes: 2,054 trades -182 R overall (halves -80 / -55 / -39 / -30 / +16 / +6),
  but since 2026-03-26 (the gate's newest two windows) +28 R / 300, PF 1.22 in the newest 180 days. Before costs it
  is ~0 in 2024 and negative in 2025 (gross halves +1 / +1 / -21 / -12 / +32 / +16): an edge of the 2026 regime, not
  only a cost effect. A guard of ATR > 12 x spread keeps it out of calm, 2024-like markets (799 trades -3 R;
  2026H1 +15 R / 321, 2026H2 +10 R / 107, newest 180 days +31 R / 235). Taken although 2024-25 lost because the
  human decided (2026-12-21) that only the newest months matter and the forward demo is the real check.
  Built in research run gold-20261222-041712.
  Signal on a closed M5 bar, server hours 02 .. 21, weekdays, one position: ATR(14) / ATR(288) < 0.9, ATR(14) > 12 x
  the current spread, and the close is below mean - 2.5 sample standard deviations of the last 20 closes (buy) or
  above mean + 2.5 (sell). Stop 1.5 ATR(14), target tp x ATR, at most 60 minutes.
PARAMS:
  tp: {default: 1.5, grid: [1.5, 1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLowvolFade : public CGoldSignal
  {
private:
   double            m_tp;

public:
                     CGoldLowvolFade(void)
     {
      m_tp = 1.5;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "tp")
        {
         m_tp = value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      return true;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6)
         return;
      if(b.hour < 2 || b.hour > 21)
         return;
      double atr = ctx.Atr(14, 1);
      double slow = ctx.Atr(288, 1);
      if(atr <= 0.0 || slow <= 0.0)
         return;
      if(atr / slow >= 0.9)
         return;
      double spread = ctx.ask - ctx.bid;
      if(spread <= 0.0 || atr <= 12.0 * spread)
         return;
      double s = 0.0, s2 = 0.0;
      for(int j = 1; j <= 20; j++)
        {
         double v = ctx.Close(j);
         if(v <= 0.0)
            return;
         s += v;
         s2 += v * v;
        }
      double m = s / 20.0;
      double var = (s2 - 20.0 * m * m) / 19.0;
      if(var <= 0.0)
         return;
      double sd = MathSqrt(var);
      double c = ctx.Close(1);
      int dir = 0;
      if(c < m - 2.5 * sd)
         dir = 1;
      else
         if(c > m + 2.5 * sd)
            dir = -1;
      if(dir == 0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = m_tp * atr;
      intent.max_hold_min = 60;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
