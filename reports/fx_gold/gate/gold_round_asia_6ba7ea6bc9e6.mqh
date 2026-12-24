/* botterter-gold
NAME: gold_round_asia
TIMEFRAME: M5
FAMILY: gold_session
RATIONALE: >
  A break of a round $50 price in the Asian session is followed, in either direction: no H4 filter and no volume
  condition, so it is a different bet from the lane's H4-side breakouts. Classic method: stops and option strikes
  cluster at round prices, and a close through one sets them off. Why GOLD in Asia: the session is thin and
  Shanghai / Tokyo retail flow watches round dollar prices.
  Python (research/gold_screen_20261224c.py, e.py, h.py; XM GOLD# M1 2024-01 .. 2026-09-23, entry at the next M1 open,
  bar spread + 0.05, US release windows out), margin 0.3 ATR, stop 1.5 ATR(14), target 2 ATR, 120 minutes: 651 trades
  +97.6 R PF 1.31, halves +6 / +3 / +23 / +29 / +18 / +18, newest 180 days +32 R / 203. The same rule on $50 grids
  shifted by 5 .. 45 dollars: -78 .. +34 R (all nine worse). It beats all of 40 draws of Asian bars followed the same
  way and of busy Asian bars in the H4 direction. Same-direction overlap with any single forward module at most 15 %,
  daily correlation at most 0.14. In London the same rule loses. The lead came from the machine screen of 2026-12-23
  (round50, asia) and the session was chosen on the same data, so part of the figure is selection.
  Signal on a closed M5 bar opened in server hours 02 .. 08, weekdays, one position: the bar opens on one side of a
  $50 multiple and closes beyond it by more than mg x ATR(14). mg 0.3 is the margin of the earlier round-number
  modules; 0 (any close beyond) was measured afterwards (+153 R / 816).
  Built in research run gold-20261223-160107.
PARAMS:
  mg: {default: 0.3, grid: [0.3, 0.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldRoundAsia : public CGoldSignal
  {
private:
   double            m_mg;

public:
                     CGoldRoundAsia(void)
     {
      m_mg = 0.3;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "mg")
        {
         m_mg = value;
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
      if(b.hour < 2 || b.hour > 8)
         return;
      double atr = ctx.Atr(14, 1);
      double o = ctx.Open(1);
      double c = ctx.Close(1);
      if(atr <= 0.0 || o <= 0.0 || c <= 0.0)
         return;
      double up = MathCeil(o / 50.0) * 50.0;
      double dn = MathFloor(o / 50.0) * 50.0;
      int dir = 0;
      if(o < up && c > up + m_mg * atr)
         dir = 1;
      else
         if(o > dn && c < dn - m_mg * atr)
            dir = -1;
      if(dir == 0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
