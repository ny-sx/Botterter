/* botterter-gold
NAME: gold_round_asia_h
TIMEFRAME: M5
FAMILY: gold_session
RATIONALE: >
  The entries, stop and target of gold_round_asia at its gated parameters (first M5 close beyond a $50 level in Asia),
  with the holding time as the parameter: 120 minutes (today) or 180. Classic rule: give a trend trade time and let the
  stop or the target end it. Holding x1.5 was better for 9 of the 10 forward modules together (technique map
  2026-12-24, one setting for all, x2 and x3 about the same). Python (M1 bars, 2024-01 .. 2026-09-24, R / drawdown):
  120 min +152.5 / 16.3, 180 min +159.1 / 11.8; newest visible year +104.3 / 16.3 and +112.1 / 10.8. No break-even
  exit: it cut R (+144.3) and deepened the drawdown (17.2). Not to run beside gold_round_asia (the same trades).
PARAMS:
  hold: {default: 180, grid: [120, 180]}
  be: {default: 0, grid: [0]}
  mg: {default: 0.0, grid: [0.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldRoundAsiaH : public CGoldSignal
  {
private:
   int               m_hold;          // maximum holding time in minutes
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
   double            m_mg;

public:
                     CGoldRoundAsiaH(void)
     {
      m_hold = 180;
      m_be = 0.0;
      m_pos_time = 0;
      m_armed = false;
      m_mg = 0.3;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "hold")
        {
         m_hold = (int)value;
         return m_hold > 0;
        }
      if(key == "be")
        {
         m_be = value;
         return m_be >= 0.0 && m_be < 100.0;
        }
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
      intent.max_hold_min = m_hold;
      intent.conviction = 1.0;
     }

   virtual void      OnTickManage(CGoldContext &ctx, GoldIntent &intent)
     {
      if(m_be <= 0.0 || ctx.position == 0)
         return;
      if(ctx.position_time != m_pos_time)
        {
         m_pos_time = ctx.position_time;
         m_armed = false;
        }
      double tp = ctx.position * (ctx.position_tp - ctx.position_price);
      double sl = ctx.position * (ctx.position_price - ctx.position_sl);
      if(tp <= 0.0 || sl <= 0.0)
         return;
      double gain = (ctx.position > 0) ? ctx.bid - ctx.position_price : ctx.position_price - ctx.ask;
      if(gain >= m_be / 100.0 * tp)
         m_armed = true;
      else
         if(m_armed && gain <= 0.05 * sl)
            intent.action = BG_CLOSE;
     }

   virtual void      Deinit(void)
     {
     }
  };
