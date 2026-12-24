/* botterter-gold
NAME: gold_slow_pool
TIMEFRAME: M15
FAMILY: gold_trend
OVERNIGHT: yes
RATIONALE: >
  Slow momentum, entered on any of seven classic signals that the backlog had put aside only because each is too rare for
  the gate on its own (6 .. 34 trades in 90 days): (1) the close leaves the 20-day mean by 1.5 or 2 standard deviations,
  (2) the 2-day efficiency ratio passes 0.15, (3) Tuesday 10:00 in the direction of Tuesday's price against Monday's
  close, (4) the prior day's high or low breaks after an inside day, (5) the first break of the prior week's high or low
  and (6) of the prior day's high or low of the day, both on the side of the daily EMA(20), (7) the H4 close leaves its
  20-bar mean by one standard deviation. GOLD trends for days because large buyers spread their orders; many slow and
  different looks at the same trend are steadier than one: over 23 families of such rules, losers included, following
  made +0.07 R a trade and fading -0.07 R (research/gold_slow_screen_20261224.py). The signals keep the definitions they
  were first screened with; target (4 x ATR(14) of H1) and holding time (at most one day, over weekday nights) are those
  of gold_week_stretch. The stop, 0.75 x ATR(14) of H1, comes from the live account: 0.01 lot may lose at most 1 % of
  300,000 JPY, which 90 % of the trades of the newest 180 days then do (6 % with 1.5 x).
  Python (XM GOLD# M1 2024-01 .. 2026-09-24, bar spread + 0.05, release windows out, one position at a time): 1,150 trades
  +303.1 R, PF 1.41, half years +18 +84 +38 +87 +45 +31, newest 180 days +62 R / 197, drawdown 20.0 R, 88 .. 117 trades in
  90 days; stops of 0.5, 1 and 1.5 x are positive too (1.5 x: the same money with twice the risk a trade). Beats 100 % of
  random bars on the side of the 20-day mean (98 % in the newest 180 days) and 100 % / 97 % of random busy bars on the H4
  side. Weak points: 37 % of the trades are entered while gold_week_stretch holds the same side (the limit set before
  looking was 30 %), longs made +253 of the +303 R, only one trade in three wins, and the seven signals were picked from
  about 230 screened ideas, so expect less than these figures.
  be = break-even exit (human decision 2026-12-24): +312.6 R with a drawdown of 19.0 R in Python, so the gate chooses.
PARAMS:
  be: {default: 0, grid: [0, 75]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldSlowPool : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
   int               m_ema;           // EMA(20) of D1

   // z score of the close at `shift` against the n closes up to and including it
   bool              ZScore(CGoldContext &ctx, const int n, const int shift, const ENUM_TIMEFRAMES tf, double &z)
     {
      double sum = 0.0;
      double sq = 0.0;
      double ref = ctx.Close(shift, tf);
      if(ref <= 0.0)
         return false;
      for(int i = 0; i < n; i++)
        {
         double v = ctx.Close(shift + i, tf);
         if(v <= 0.0)
            return false;
         sum += v - ref;
         sq += (v - ref) * (v - ref);
        }
      double var = (sq - sum * sum / n) / (n - 1);
      if(var <= 0.0)
         return false;
      z = -(sum / n) / MathSqrt(var);
      return true;
     }

   // signed efficiency ratio of the 192 bars (2 days) ending at `shift`: net move / sum of the moves
   bool              Efficiency(CGoldContext &ctx, const int shift, double &er)
     {
      const int n = 192;
      double path = 0.0;
      double last = ctx.Close(shift);
      double v = last;
      for(int i = 1; i <= n; i++)
        {
         double w = ctx.Close(shift + i);
         if(w <= 0.0)
            return false;
         path += MathAbs(v - w);
         v = w;
        }
      if(path <= 0.0)
         return false;
      er = (last - v) / path;
      return true;
     }

   // true when no earlier closed bar since `from` (server 02:00 .. 21:59, weekdays) closed beyond the level
   bool              FirstBeyond(CGoldContext &ctx, const datetime from, const double level, const int dir)
     {
      for(int k = 2; k < 700; k++)
        {
         datetime t = ctx.Time(k);
         if(t < from)
            break;
         MqlDateTime q;
         TimeToStruct(t, q);
         if(q.hour < 2 || q.hour > 21 || q.day_of_week == 0 || q.day_of_week == 6)
            continue;
         if(dir * (ctx.Close(k) - level) > 0.0)
            return false;
        }
      return true;
     }

public:
                     CGoldSlowPool(void)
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
      if(b.day_of_week == 0 || b.day_of_week == 6)
         return;
      if(b.hour < 2 || b.hour > 21)
         return;
      double c1 = ctx.Close(1);
      double c2 = ctx.Close(2);
      if(c1 <= 0.0 || c2 <= 0.0)
         return;
      bool up = false;
      bool dn = false;
      double z = 0.0;
      double p = 0.0;
      // 1. the close leaves the 20-day mean (1840 bars)
      if(ZScore(ctx, 1840, 1, PERIOD_CURRENT, z) && MathAbs(z) > 1.5 && ZScore(ctx, 1840, 2, PERIOD_CURRENT, p))
         for(double k = 1.5; k < 2.1; k += 0.5)
           {
            if(z > k && p <= k)
               up = true;
            if(z < -k && p >= -k)
               dn = true;
           }
      // 2. the 2-day efficiency ratio
      if(Efficiency(ctx, 1, z) && MathAbs(z) > 0.15 && Efficiency(ctx, 2, p))
        {
         if(z > 0.15 && p <= 0.15)
            up = true;
         if(z < -0.15 && p >= -0.15)
            dn = true;
        }
      double dc = ctx.Close(1, PERIOD_D1);
      double dh = ctx.High(1, PERIOD_D1);
      double dl = ctx.Low(1, PERIOD_D1);
      double ema = ctx.Buffer(m_ema, 0, 1);
      if(dc > 0.0 && dh > 0.0 && dl > 0.0)
        {
         // 3. Tuesday 10:00 against Monday's close
         if(b.day_of_week == 2 && b.hour == 9 && b.min == 45)
           {
            if(c1 > dc)
               up = true;
            if(c1 < dc)
               dn = true;
           }
         // 4. the prior day's range breaks after an inside day
         if(dh < ctx.High(2, PERIOD_D1) && dl > ctx.Low(2, PERIOD_D1))
           {
            if(c1 > dh && c2 <= dh)
               up = true;
            if(c1 < dl && c2 >= dl)
               dn = true;
           }
         if(ema != EMPTY_VALUE && ema > 0.0)
           {
            bool trend_up = dc > ema;
            datetime day = (datetime)((long)ctx.bar_time / 86400 * 86400);
            datetime week = (datetime)((long)day - (long)(b.day_of_week - 1) * 86400);
            double wh = ctx.High(1, PERIOD_W1);
            double wl = ctx.Low(1, PERIOD_W1);
            // 5. the first close beyond the prior week's range
            if(trend_up && wh > 0.0 && c1 > wh && FirstBeyond(ctx, week, wh, 1))
               up = true;
            if(!trend_up && wl > 0.0 && c1 < wl && FirstBeyond(ctx, week, wl, -1))
               dn = true;
            // 6. the first close beyond the prior day's range
            if(trend_up && c1 > dh && FirstBeyond(ctx, day, dh, 1))
               up = true;
            if(!trend_up && c1 < dl && FirstBeyond(ctx, day, dl, -1))
               dn = true;
           }
        }
      // 7. the H4 bar that just closed left its 20-bar mean by one standard deviation (closes at 08, 12, 16 and 20)
      if(b.min == 45 && b.hour % 4 == 3 && b.hour >= 7)
         if(ZScore(ctx, 20, 1, PERIOD_H4, z) && ZScore(ctx, 20, 2, PERIOD_H4, p))
           {
            if(z > 1.0 && p <= 1.0)
               up = true;
            if(z < -1.0 && p >= -1.0)
               dn = true;
           }
      if(up == dn)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      intent.action = up ? BG_BUY : BG_SELL;
      intent.sl_dist = 0.75 * atr;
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
