/* botterter-gold
NAME: gold_round_asia_be
TIMEFRAME: M5
FAMILY: gold_session
RATIONALE: >
  The entries, stop, target and holding time of gold_round_asia at its gated parameters, with a break-even exit (human
  decision 2026-12-24, wiki/fx_gold/gold_level_break_vol_be.md): once the trade has gone be % of the way to its target
  it is closed when the price comes back to the entry + 0.05 x the stop distance; a move that ran and came all the way
  back has failed. The entry idea and its evidence are in gold_round_asia.mqh. Python (M1 bars, newest visible year, R /
  drawdown): +107.0 R / 16.3 R without, +104.5 R / 12.3 R with (whole data: drawdown 16.3 R -> 17.2 R). M1 Python flatters
  exits, so the tester and the gate decide; be 0 = the exit of gold_round_asia. Not to run beside gold_round_asia (the
  same trades): a human decides on replacing it. The close comes from the EA, not from a moved server-side stop.
PARAMS:
  be: {default: 75, grid: [0, 75]}
  mg: {default: 0.0, grid: [0.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldRoundAsiaBe : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
   double            m_mg;

public:
                     CGoldRoundAsiaBe(void)
     {
      m_be = 75.0;
      m_pos_time = 0;
      m_armed = false;
      m_mg = 0.3;
     }

   virtual bool      SetParam(const string key, const double value)
     {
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
      intent.max_hold_min = 120;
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
