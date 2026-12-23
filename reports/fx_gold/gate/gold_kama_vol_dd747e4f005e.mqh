/* botterter-gold
NAME: gold_kama_vol
TIMEFRAME: M15
FAMILY: gold_trend
RATIONALE: >
  Kaufman's adaptive moving average (10, 2, 30) hardly moves in noise and follows quickly in an efficient move. The first
  M15 close more than 0.5 ATR(14) beyond it, on heavy tick volume (> vol x the 96-bar median), is taken in its
  direction. No H4 trend filter on purpose: the forward modules all share that filter. Why GOLD: gold alternates between
  long noisy ranges and fast efficient moves, and busy bars continue better than quiet ones.
  Python (research/gold_screen_20261223e.py, g.py; XM GOLD# M1 2024-01 .. 2026-09-23), stop 1.5 ATR(14), target 2 ATR,
  180 minutes, vol 1.5: 1,441 trades +40.9 R PF 1.06, halves +6 / +7 / -7 / +4 / +35 / -3, newest 180 days +22 R / 204;
  vol 1.2: 2,482 trades +2 R (newest 180 days +22 R / 418). Random busy bars followed the same way: -31 R on average.
  Weak point: most of the profit is 2026H1, and a 1.0 ATR band at vol 1.2 makes -59 R. One of about 31 ideas screened
  in run gold-20261223-100107.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position.
PARAMS:
  vol: {default: 1.5, grid: [1.5, 1.2]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldKamaVol : public CGoldSignal
  {
private:
   double            m_vol;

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
                     CGoldKamaVol(void)
     {
      m_vol = 1.5;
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
      double atr2 = ctx.Atr(14, 2);
      if(atr <= 0.0 || atr2 <= 0.0 || ctx.Bars() < 320)
         return;
      // adaptive average over the last 300 closed bars (the start value has faded out by then)
      double ama = ctx.Close(300), prev = 0.0;
      for(int i = 299; i >= 1; i--)
        {
         double path = 0.0;
         for(int j = 0; j < 10; j++)
            path += MathAbs(ctx.Close(i + j) - ctx.Close(i + j + 1));
         double er = (path > 0.0) ? MathAbs(ctx.Close(i) - ctx.Close(i + 10)) / path : 0.0;
         double sc = er * (2.0 / 3.0 - 2.0 / 31.0) + 2.0 / 31.0;
         prev = ama;
         ama = ama + sc * sc * (ctx.Close(i) - ama);
        }
      double c1 = ctx.Close(1), c2 = ctx.Close(2);
      int dir = 0;
      if(c1 > ama + 0.5 * atr && c2 <= prev + 0.5 * atr2)
         dir = 1;
      else
         if(c1 < ama - 0.5 * atr && c2 >= prev - 0.5 * atr2)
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
  };
