/* botterter-gold
NAME: gold_flow_imbalance
TIMEFRAME: M15
FAMILY: gold_other
RATIONALE: >
  Order-flow imbalance read from tick volume: inside the last closed M15 bar, the tick volume of the M1 bars that
  closed up minus that of the M1 bars that closed down, divided by the bar's tick volume (a tick-rule proxy for
  signed volume, as in the "buy / sell volume" and on-balance-volume literature). A busy M15 bar (tick volume above
  1.2 x its one-day median) whose flow is one-sided (|imbalance| > imb) in the direction of the H4 trend is taken as
  informed participation and followed. Why GOLD: gold's London / New York flows arrive in bursts, and the lane has
  found that moves carried by participation continue (gold_level_break_vol and gold_psar_vol passed the gate).
  Python (research/gold_screen_20261222l.py, n.py, o.py; XM GOLD# M1 2024-01 .. 2026-09-24, entry at the next M1
  open, bar spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes:
  imb 0.4 / vol 1.2: 1,224 trades +51.2 R PF 1.10 (halves +7 / -0 / +6 / -7 / +34 / +11; since 2026-03-26
  +28.4 R / 195, 1.5 a day; newest 180 days PF 1.38); imb 0.3 / vol 1.2: 2,188 trades +45.2 R (since 2026-03-26
  +17.1 R / 369); imb 0.3 / vol 1.5: 1,259 +68.7 R. Caveat: random high-volume M15 bars in the H4 direction
  (placebos) gave +9 / +28 / +78 R over a similar count, so "H4 + volume" alone is mildly positive; the imbalance
  adds mostly in the newest months (placebos' newest 180 days -6 / -5 / +0 R vs +20 .. +29 R). About 35 % of its
  bars overlap gold_psar_vol or gold_level_break_vol signals; the rest +39 R / 909 (imb 0.3 / vol 1.5).
  Grid points below ~0.8 trades a day in 2026 are left out (imb 0.4 / vol 1.5: 0.68 a day; gate job 8's lesson).
  Built in research run gold-20261222-160107.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position: M1 bars inside the M15 bar (open time
  >= the M15 bar's open), imbalance = sum(sign(close - open) x tick volume) / sum(tick volume) > imb (buy) or
  < -imb (sell); M15 tick volume of bar 1 > 1.2 x the median of bars 1 .. 96; H4 close above (below) its EMA50.
  Stop 1.5 ATR(14), target 2 ATR, at most 180 minutes.
PARAMS:
  imb: {default: 0.4, grid: [0.4, 0.3]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldFlowImbalance : public CGoldSignal
  {
private:
   double            m_imb;
   int               m_h_e50;

   // tick volume of the last closed bar divided by the median of the last 96 closed bars (0 when unknown)
   double            VolumeRatio(CGoldContext &ctx)
     {
      double v[];
      if(ArrayResize(v, 96) != 96)
         return 0.0;
      for(int j = 0; j < 96; j++)
        {
         v[j] = (double)ctx.Volume(j + 1);
         if(v[j] <= 0.0)
            return 0.0;
        }
      double last = v[0];
      ArraySort(v);
      double med = 0.5 * (v[47] + v[48]);
      if(med <= 0.0)
         return 0.0;
      return last / med;
     }

   // signed tick volume of the M1 bars inside the last closed M15 bar / their tick volume (2 when unknown)
   double            Imbalance(CGoldContext &ctx)
     {
      datetime start = ctx.Time(1);
      if(start <= 0)
         return 2.0;
      double sv = 0.0;
      double tv = 0.0;
      for(int j = 1; j <= 20; j++)
        {
         datetime t = ctx.Time(j, PERIOD_M1);
         if(t <= 0)
            return 2.0;
         if(t < start)
            break;
         if(t >= start + 900)
            continue;
         double o = ctx.Open(j, PERIOD_M1);
         double c = ctx.Close(j, PERIOD_M1);
         double v = (double)ctx.Volume(j, PERIOD_M1);
         tv += v;
         if(c > o)
            sv += v;
         else
            if(c < o)
               sv -= v;
        }
      if(tv <= 0.0)
         return 2.0;
      return sv / tv;
     }

public:
                     CGoldFlowImbalance(void)
     {
      m_imb = 0.4;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "imb")
        {
         m_imb = value;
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
      if(atr <= 0.0)
         return;
      double im = Imbalance(ctx);
      if(im > 1.5)
         return;
      int dir = 0;
      if(im > m_imb)
         dir = 1;
      else
         if(im < -m_imb)
            dir = -1;
      if(dir == 0)
         return;
      double hc = ctx.Close(1, PERIOD_H4);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      if(hc <= 0.0 || h50 == EMPTY_VALUE)
         return;
      if(dir > 0 && !(hc > h50))
         return;
      if(dir < 0 && !(hc < h50))
         return;
      if(VolumeRatio(ctx) <= 1.2)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 180;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
