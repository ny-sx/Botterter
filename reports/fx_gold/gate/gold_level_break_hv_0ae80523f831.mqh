/* botterter-gold
NAME: gold_level_break_hv
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  Key-level breakouts, traded only while gold is in a high-volatility burst. Classic method: stops cluster beyond
  obvious levels (round numbers, the last swing high / low, the prior day's high / low); breakout EAs sold for gold
  (swing-level stop orders, range breaks) trade exactly these. What this adds: a volatility-regime switch. The
  literature on intraday momentum (gold and metal futures, ETFs) finds it stronger on high-volatility days, and the
  GOLD data agree: on XM GOLD# M1 2024-01 .. 2026-07-10 (Python, next M1 open, bar spread + 0.05, US release windows
  out) the same level breaks lose when the M5 ATR is below its usual level (any level, H4 trend: 1,182 trades -70 R)
  and win when it is above (ATR(14) / mean true range of the last 288 M5 bars > 1.2: any level, no trend filter 1,792
  trades +120 R PF 1.14, every half year positive +25 / +9 / +22 / +46 / +17; with the H4 trend 1,094 trades +124 R
  PF 1.25, halves +38 / -1 / +38 / +10 / +40). Pure M1 high-frequency rules from the same survey (3-bar M1 bursts,
  M1 micro-range breaks, momentum-loss fades) lost even before costs in every half year. Built in the interactive
  session of 2026-12-21 (human request: use the recent high volatility, trade more often, learn from EAs worldwide;
  research/gold_hf*_20261221.py).
  Signal on a closed M5 bar, server hours 02 .. 21, weekdays, one position: the volatility ratio is above 1.2, and
  the bar breaks one of (a) a $50 multiple (opened below it, closed more than 0.3 ATR beyond), (b) the latest
  confirmed H1 5-bar fractal high / low (previous M5 close on the other side), (c) the prior server day's high / low
  (previous M5 close on the other side); a buy wins over a sell on the same bar. trend = 1 also needs the last closed
  H4 bar on the same side of H4 EMA(50). Stop 1.5 ATR(14), target 2 ATR, at most 120 minutes.
  Note (interactive session 2026-12-22, human request): rules unchanged. Resubmitted because gate job 4
  (v30e22b5ccfd3) stopped without any evaluation ("the framework wrote no summary", a ~10 s tester flake; the gate
  now retries those). About 70 % of its signals are also gold_level_break_vol's (on the forward demo since 12-22).
PARAMS:
  trend: {default: 1, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakHv : public CGoldSignal
  {
private:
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
                     CGoldLevelBreakHv(void)
     {
      m_trend = 1;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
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
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
