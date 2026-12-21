/* botterter-gold
NAME: gold_round_break
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  Round-number breakout. Classic method: price levels at round numbers gather resting orders (stops beyond them,
  take-profits and option strikes at them); once a level gives way the stops behind it push price further. Why
  GOLD: retail and option flow in gold clusters at whole $50 / $100 levels, and gold moves several dollars an M5 bar
  in 2025-26 while the KIWAMI spread is about 0.2 USD. Found in the broad screen of 2026-12-21 (interactive session,
  human request to backtest many strategies beyond the comments; research/gold_wide_20261221.py, gold_round_20261221.py).
  Signal: a closed M5 bar that opened below a multiple of `step` USD, traded through it and closed more than 0.3 ATR(14,
  simple mean) beyond it (mirror for sells); trend = 1 also requires the last closed H4 bar on the same side of H4
  EMA(50). Stop 1.5 ATR, target 2 ATR, at most 120 minutes, server hours 02 .. 21 (bar open), weekdays, one position.
  Python exploration on XM GOLD# M1 2024-01 .. 2026-07-10 (next M1 open, bar spread + 0.05, US release windows out):
  step 50 trend 0 1,776 trades +127 R PF 1.14 (halves +20 / +15 / +41 / +41 / +4); step 50 trend 1 1,037 trades
  +136 R PF 1.28 (every half positive: +22 / +19 / +35 / +13 / +47); step 100 trend 0 871 trades +75 R PF 1.17;
  step 25 +8 R (no edge). Placebo, the same rule at levels $25 or $13 off the $50 grid: -120 R / -144 R (about the
  cost), so the edge is the round level itself, not the breakout rule.
PARAMS:
  step: {default: 50, grid: [50, 100]}
  trend: {default: 1, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldRoundBreak : public CGoldSignal
  {
private:
   double            m_step;
   int               m_trend;
   int               m_h_e50;

public:
                     CGoldRoundBreak(void)
     {
      m_step = 50.0;
      m_trend = 1;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "step")
        {
         m_step = value;
         return true;
        }
      if(key == "trend")
        {
         m_trend = (int)value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H4, 50, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_e50 != INVALID_HANDLE && m_step > 0.0;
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
      double o = ctx.Open(1);
      double h = ctx.High(1);
      double l = ctx.Low(1);
      double c = ctx.Close(1);
      if(atr <= 0.0 || o <= 0.0)
         return;
      double up = MathCeil(o / m_step) * m_step;
      double dn = MathFloor(o / m_step) * m_step;
      int dir = 0;
      if(o < up && h >= up && c > up + 0.3 * atr)
         dir = 1;
      else
         if(o > dn && l <= dn && c < dn - 0.3 * atr)
            dir = -1;
      if(dir == 0)
         return;
      if(m_trend == 1)
        {
         double hc = ctx.Close(1, PERIOD_H4);
         double h50 = ctx.Buffer(m_h_e50, 0, 1);
         if(hc <= 0.0 || h50 == EMPTY_VALUE)
            return;
         if(dir > 0 && !(hc > h50))
            return;
         if(dir < 0 && !(hc < h50))
            return;
        }
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
