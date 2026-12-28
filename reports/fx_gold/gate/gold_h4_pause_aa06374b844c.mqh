/* botterter-gold
NAME: gold_h4_pause
TIMEFRAME: M15
FAMILY: gold_trend
OVERNIGHT: yes
RATIONALE: >
  Inside bar, a classic pause pattern, on H4: a bar that stays inside the range of the one before it is a rest of some
  hours. The first M15 close more than 0.1 x ATR(14) of H1 beyond that bar within the next 24 hours ends the rest; it is
  followed when it points to the side of the daily trend (the last closed D1 bar against its EMA(20)); a first break
  against that side uses the pause bar up without a trade. GOLD moves for days because large orders are spread over many
  sessions, so a rest inside such a move is more often a stop on the way than its end. Stop 1.5 and target 4 x ATR(14) of
  H1, at most one day, over weekday nights: the exit of the slow modules, fixed before the first look.
  Python (XM GOLD# M1 2024-01 .. 2026-09-28, bar spread + 0.05, release windows out): 247 trades +28.6 R, PF 1.24, half
  years -3.0 -0.2 +16.7 +6.9 +4.0 +4.3, newest 180 days +10.5 R / 37, drawdown 15.0 R. 2015-08 .. 2020: +0.036 R a trade /
  513, 4 of 6 years. Five neighbours named before looking have a mean t of +1.20. Beats 74 % of random busy M15 bars on
  the H4 side (80 % in the newest 180 days). Weak points: 74 % is close to the line of 70 %, nothing was earned in 2024,
  shorts lost 10.7 R (longs +39.3 R), 36 % of the trades are entered while gold_slow_pool holds the same side.
  be = break-even exit (human decision 2026-12-24): +29.8 R with the same drawdown in Python, so the gate chooses.
PARAMS:
  be: {default: 0, grid: [0, 75]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldH4Pause : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
   int               m_ema;           // EMA(20) of D1

   // ATR(14) of the H1 bars that were closed at time `t`
   double            HourAtr(CGoldContext &ctx, const datetime t)
     {
      for(int s = 1; s < 60; s++)
        {
         datetime q = ctx.Time(s, PERIOD_H1);
         if(q <= 0)
            return 0.0;
         if(q + 3600 <= t)
            return ctx.Atr(14, s, PERIOD_H1);
        }
      return 0.0;
     }

   // true when no closed M15 bar from `from` up to the one before the last closed beyond hi / lo by 0.1 ATR(H1)
   bool              Untouched(CGoldContext &ctx, const datetime from, const double hi, const double lo)
     {
      for(int k = 2; k < 110; k++)
        {
         datetime t = ctx.Time(k);
         if(t < from)
            break;
         double c = ctx.Close(k);
         if(c <= hi && c >= lo)
            continue;
         double a = HourAtr(ctx, t + 900);
         if(c > hi + 0.1 * a || c < lo - 0.1 * a)
            return false;
        }
      return true;
     }

public:
                     CGoldH4Pause(void)
     {
      m_be = 0.0;
      m_pos_time = 0;
      m_armed = false;
      m_ema = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "be")
        {
         m_be = value;
         return m_be >= 0.0 && m_be < 100.0;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_ema = iMA(ctx.Symbol(), PERIOD_D1, 20, 0, MODE_EMA, PRICE_CLOSE);
      return m_ema != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6 || b.hour < 2 || b.hour > 21)
         return;
      double c1 = ctx.Close(1);
      double dc = ctx.Close(1, PERIOD_D1);
      double ema = ctx.Buffer(m_ema, 0, 1);
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(c1 <= 0.0 || dc <= 0.0 || ema == EMPTY_VALUE || ema <= 0.0 || atr <= 0.0)
         return;
      bool up = dc > ema;
      bool go = false;
      for(int s = 1; s <= 8 && !go; s++)
        {
         datetime end = ctx.Time(s, PERIOD_H4) + 14400;
         if(end > ctx.bar_time)
            continue;                                   // not closed before the signal bar opened
         if(ctx.bar_time >= end + 86400)
            break;
         double hi = ctx.High(s, PERIOD_H4);
         double lo = ctx.Low(s, PERIOD_H4);
         if(hi <= 0.0 || lo <= 0.0 || hi >= ctx.High(s + 1, PERIOD_H4) || lo <= ctx.Low(s + 1, PERIOD_H4))
            continue;
         if(up ? (c1 <= hi + 0.1 * atr) : (c1 >= lo - 0.1 * atr))
            continue;
         go = Untouched(ctx, end, hi, lo);
        }
      if(!go)
         return;
      intent.action = up ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 4.0 * atr;
      intent.max_hold_min = 1440;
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
      if(m_ema != INVALID_HANDLE)
         IndicatorRelease(m_ema);
     }
  };
