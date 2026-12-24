/* botterter-gold
NAME: gold_level_break_hv_h15
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  The entries, stop and target of gold_level_break_hv at its gated parameters, held 1.5 x as long (180 instead of 120
  minutes; human decision 2026-12-24, wiki/fx_gold/technique_map.md): a trade that has reached neither its stop nor its
  target is given more time. The entry idea and its evidence are in gold_level_break_hv.mqh. Python (M1 bars, 2024-01 ..
  2026-09-23) on all 10 forward modules together: +644 R -> +702 R, 9 of 10 modules and every half year better, whole
  drawdown 48.7 R -> 53.0 R, newest year 34.1 R -> 28.7 R; x2 and x3 alike. One of about 30 variants measured, so the
  tester decides; hold 120 = the exit of gold_level_break_hv. Not to run beside gold_level_break_hv (the same
  trades): a human decides on replacing it.
PARAMS:
  hold: {default: 180, grid: [120, 180]}
  trend: {default: 1, grid: [1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakHvH15 : public CGoldSignal
  {
private:
   int               m_hold;          // minutes
   int               m_trend;
   int               m_h_e50;

   // the latest H1 5-bar fractal high (want_high) or low whose two right-hand bars have closed (shift >= 3)
   double            Fractal(CGoldContext &ctx, const bool want_high)
     {
      for(int j = 3; j < 500; j++)
        {
         if(want_high)
           {
            double v = ctx.High(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v > ctx.High(j - 1, PERIOD_H1) && v > ctx.High(j - 2, PERIOD_H1) &&
               v > ctx.High(j + 1, PERIOD_H1) && v > ctx.High(j + 2, PERIOD_H1))
               return v;
           }
         else
           {
            double v = ctx.Low(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v < ctx.Low(j - 1, PERIOD_H1) && v < ctx.Low(j - 2, PERIOD_H1) &&
               v < ctx.Low(j + 1, PERIOD_H1) && v < ctx.Low(j + 2, PERIOD_H1))
               return v;
           }
        }
      return 0.0;
     }

public:
                     CGoldLevelBreakHvH15(void)
     {
      m_hold = 180;
      m_trend = 1;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "hold")
        {
         m_hold = (int)MathRound(value);
         return m_hold > 0;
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
      return m_h_e50 != INVALID_HANDLE;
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
      double base = ctx.Atr(288, 1);
      if(atr <= 0.0 || base <= 0.0)
         return;
      if(atr / base <= 1.2)
         return;
      double o = ctx.Open(1);
      double h = ctx.High(1);
      double l = ctx.Low(1);
      double c = ctx.Close(1);
      double pc = ctx.Close(2);
      if(o <= 0.0 || pc <= 0.0)
         return;
      // (a) round $50
      double up = MathCeil(o / 50.0) * 50.0;
      double dn = MathFloor(o / 50.0) * 50.0;
      bool buy = (o < up && h >= up && c > up + 0.3 * atr);
      bool sell = (o > dn && l <= dn && c < dn - 0.3 * atr);
      // (b) the latest confirmed H1 fractal high / low
      double sh = Fractal(ctx, true);
      double sl = Fractal(ctx, false);
      if(sh > 0.0 && c > sh && pc <= sh)
         buy = true;
      if(sl > 0.0 && c < sl && pc >= sl)
         sell = true;
      // (c) the prior server day's high / low
      double pdh = ctx.High(1, PERIOD_D1);
      double pdl = ctx.Low(1, PERIOD_D1);
      if(pdh > 0.0 && c > pdh && pc <= pdh)
         buy = true;
      if(pdl > 0.0 && c < pdl && pc >= pdl)
         sell = true;
      int dir = buy ? 1 : (sell ? -1 : 0);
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
      intent.max_hold_min = m_hold;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
