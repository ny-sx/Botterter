/* botterter-gold
NAME: gold_asia_impulse
TIMEFRAME: M15
FAMILY: gold_session
RATIONALE: >
  Short-term momentum of the Asian morning. When the move of the last hour (four M15 closes) first exceeds k standard
  deviations of such moves (last 460 bars, about five days) between 03:00 and 07:00 server time, follow it. Why GOLD:
  Shanghai and Tokyo trade physical and futures gold in these hours, the book is thinner than in London and an order
  flow that starts there tends to go on; the same rule loses in London (-18 R) and New York (-8 R), and fading it in
  Asia loses (-42 R). No H4 trend filter: only 54 % of the signals are on the H4 side, and 51 % are long.
  Python (research/gold_screen_20261223h.py, i.py; XM GOLD# M1 2024-01 .. 2026-09-23), stop 1.5 ATR(14), target 2 ATR,
  180 minutes. As first screened, k 1.5: 486 trades +32.2 R PF 1.15, newest 180 days +6 R / 117. The neighbours k 1.25
  (692 trades +49 R, halves -9 / +12 / +21 / +17 / +17 / -8, newest 180 days +5 R / 163) and k 1.0 (885 trades +62 R,
  newest +13 R / 204) are used here because 1.5 gives too few trades for the 90-day holdout; k 2.0 makes -2 R. Random
  Asian bars followed the same way: -8 R on average, but +4 R in the newest 180 days, so the recent edge is small.
  Shorter M5 / M15 Asian bursts lost to costs earlier (backlog, 2026-12-22). One of about 31 ideas screened in run
  gold-20261223-100107.
PARAMS:
  k: {default: 1.25, grid: [1.25, 1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldAsiaImpulse : public CGoldSignal
  {
private:
   double            m_k;

   // the one-hour move that ends at the closed bar `shift`, in standard deviations of the last 460 such moves
   bool              MoveScore(CGoldContext &ctx, const int shift, double &score)
     {
      const int n = 460;
      double sum = 0.0, sq = 0.0;
      double last = 0.0;
      for(int j = 0; j < n; j++)
        {
         double c0 = ctx.Close(shift + j), c4 = ctx.Close(shift + j + 4);
         if(c0 <= 0.0 || c4 <= 0.0)
            return false;
         double m = c0 - c4;
         if(j == 0)
            last = m;
         sum += m;
         sq += m * m;
        }
      double var = (sq - sum * sum / n) / (n - 1);
      if(var <= 0.0)
         return false;
      score = last / MathSqrt(var);
      return true;
     }

public:
                     CGoldAsiaImpulse(void)
     {
      m_k = 1.25;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "k")
        {
         m_k = value;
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
      if(b.hour < 3 || b.hour > 6)
         return;
      double atr = ctx.Atr(14, 1);
      double z1 = 0.0, z2 = 0.0;
      if(atr <= 0.0 || ctx.Bars() < 480 || !MoveScore(ctx, 1, z1) || !MoveScore(ctx, 2, z2))
         return;
      if(z1 > m_k && z2 <= m_k)
         intent.action = BG_BUY;
      else
         if(z1 < -m_k && z2 >= -m_k)
            intent.action = BG_SELL;
         else
            return;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 180;
      intent.conviction = 1.0;
     }
  };
