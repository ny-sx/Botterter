/* botterter-gold
NAME: gold_absorption
TIMEFRAME: M15
FAMILY: gold_pattern
RATIONALE: >
  Absorption of a counter-trend push (Wyckoff / volume-spread analysis: effort without result). In an H4 up-trend (H4
  close above its EMA50) an M15 bar takes the previous bar's low on heavy tick volume (> vol x the 96-bar median) but
  closes in its upper half: the sellers were absorbed, so buy. Mirror for down. Why GOLD: stop runs against the larger
  trend are frequent around the session opens, and tick volume shows the participation.
  Python (research/gold_screen_20261223a.py, b.py; XM GOLD# M1 2024-01 .. 2026-09-23, entry at the next M1 open, bar
  spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes, vol 1.5: 1,617 trades +65.8 R
  PF 1.10, halves +13 / +8 / -1 / +36 / +10 / -0, newest 180 days only +5 R / 222. vol 1.2: 2,842 trades +53 R; no
  volume condition -79 R. Random busy bars in the H4 direction: +21 R on average (p90 +69) and +10 R in the newest 180
  days, so the rule does not beat that baseline recently. Only 3 % of its bars are gold_psar_vol signals.
  Built in research run gold-20261223-040107; one of about 32 ideas screened in it.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position.
PARAMS:
  vol: {default: 1.5, grid: [1.5, 1.2]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldAbsorption : public CGoldSignal
  {
private:
   double            m_vol;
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

public:
                     CGoldAbsorption(void)
     {
      m_vol = 1.5;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "vol")
        {
         m_vol = value;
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
      double hc = ctx.Close(1, PERIOD_H4);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      if(atr <= 0.0 || hc <= 0.0 || h50 == EMPTY_VALUE)
         return;
      bool up = hc > h50;
      double h1 = ctx.High(1), l1 = ctx.Low(1), c1 = ctx.Close(1);
      double mid = 0.5 * (h1 + l1);
      int dir = 0;
      if(up && l1 < ctx.Low(2) && c1 > mid)
         dir = 1;
      else
         if(!up && h1 > ctx.High(2) && c1 < mid)
            dir = -1;
      if(dir == 0)
         return;
      if(VolumeRatio(ctx) <= m_vol)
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
