/* botterter-gold
NAME: gold_rare_pool
TIMEFRAME: M5
FAMILY: gold_trend
OVERNIGHT: yes
SEEN: yes
RATIONALE: >
  Four signals about moves of several days that the backlog kept as bundle candidates because each is too rare for the
  gate on its own (15 .. 100 trades since 2024), traded as one module, one position at a time, at the human's request of
  2026-12-30. Definitions, stops, targets and holding times are those they were first screened with; nothing was tuned
  for the pool. (1) bigday: yesterday's range was above 1.3 x the D1 ATR of the day before and the close lay in the outer
  quarter of it: follow at 02:15. (2) monday: on Monday 02:15 price is more than 1.5 x ATR(D1) away from 480 M15 bars
  earlier: follow. (3) flag: a flag (two falling highs and lows, nearly parallel, after a pole of 3 ATR) on M15, M30, H1
  or H4 breaks on an M5 close: follow; the stop lies outside the flag, the target is twice as far. (4) grow3: three days
  the same way, each with a larger range, then the first M15 close of the next day (09:00 .. 20:59) beyond the middle of
  day three: against the run. Why GOLD: large buyers and sellers spread their orders over days, so a decisive day or week
  tends to go on; when a run has widened for three days, its late followers are easy to shake out.
  Python (XM GOLD# M1 2024-01 .. 2026-09, bar spread + 0.05, release windows out): 220 trades, +0.343 R a trade, 6 of 6
  half years above 0, drawdown 8 R, newest 180 visible days +3.8 R / 29, about 20 trades in 90 days, above 100 % of 200
  random draws with the same months, sides, stops and targets; at most 27 % of the entries while a forward module holds
  the same side. The pass lines were written down before this was computed (wiki/fx_gold/prereg_20261230_bear_pool.md).
  Weak points: 2015-2020 gives +0.028 R / 434 (3 of 6 years, no better than random entries), the four were kept because
  they looked good on these very bars, and longs made +0.55 R a trade against +0.07 R for shorts. Expect less.
  be = break-even exit: +0.345 R / 221 with a drawdown of 7 R (2015-2020 +0.036 R / 434), so the gate chooses.
PARAMS:
  be: {default: 0, grid: [0, 75]}
*/
#include <Botterter/Gold/Framework.mqh>

// The flags are found again from closed bars at every new bar of their timeframe, so a restart of the EA changes nothing.
// Falling prices are read as rising ones: side -1 works on the prices times -1 with high and low exchanged.
class CGoldRarePool : public CGoldSignal
  {
private:
   double            m_be;            // % of the way to the target that arms the break-even exit (0 = off)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;
   // the bars of one timeframe and side while its flags are searched, oldest first
   double            m_o[420];
   double            m_h[420];
   double            m_l[420];
   double            m_c[420];
   double            m_a[420];        // ATR(14) of that timeframe
   // the flags of the timeframes M15, M30, H1, H4: 60 places each
   datetime          m_last[4];       // the newest closed bar at the last search
   int               m_n[4];
   datetime          f_time[240];     // the bar whose close made the flag known (k)
   int               f_side[240];
   int               f_shift[240];    // shift of k since the last search
   int               f_age[240];      // bars after k in which it may break
   double            f_u0[240];       // upper line at k and its slope per bar
   double            f_us[240];
   double            f_l0[240];       // lower line
   double            f_ls[240];
   double            f_low[240];      // the last low inside the flag
   double            f_atr[240];
   datetime          f_hit[240];      // the M5 bar that broke it first (0 = none so far)
   double            f_line[240];     // the upper line at that bar
   bool              f_over[240];     // it can break no more
   // the flags of the search before (their f_hit, f_line and f_over are kept)
   datetime          g_time[60];
   int               g_side[60];
   double            g_u0[60];
   datetime          g_hit[60];
   double            g_line[60];
   bool              g_over[60];

   ENUM_TIMEFRAMES   FlagTf(const int t)
     {
      if(t == 0)
         return PERIOD_M15;
      if(t == 1)
         return PERIOD_M30;
      if(t == 2)
         return PERIOD_H1;
      return PERIOD_H4;
     }
   int               FlagMin(const int t)
     {
      if(t == 0)
         return 15;
      if(t == 1)
         return 30;
      if(t == 2)
         return 60;
      return 240;
     }
   double            Top(const int i)    { return MathMax(m_o[i], m_c[i]); }
   double            Bottom(const int i) { return MathMin(m_o[i], m_c[i]); }

   // fills m_o .. m_a with the newest closed bars; returns how many there are
   int               LoadBars(CGoldContext &ctx, const int t, const int side)
     {
      ENUM_TIMEFRAMES tf = FlagTf(t);
      int n = ctx.Bars(tf) - 16;
      if(n > 420)
         n = 420;
      if(n < 60)
         return 0;
      double tr[14];
      double sum = 0.0;
      for(int i = 0; i < 14; i++)
         tr[i] = 0.0;
      double pc = ctx.Close(n + 14, tf);
      for(int s = n + 13; s >= 1; s--)
        {
         double h = ctx.High(s, tf);
         double l = ctx.Low(s, tf);
         double c = ctx.Close(s, tf);
         double v = MathMax(h, pc) - MathMin(l, pc);
         int q = s % 14;
         tr[q] = v;
         pc = c;
         if(s > n)
            continue;
         sum = 0.0;
         for(int i = 0; i < 14; i++)
            sum += tr[i];
         int x = n - s;
         m_a[x] = sum / 14.0;
         m_o[x] = side * ctx.Open(s, tf);
         m_c[x] = side * c;
         m_h[x] = (side > 0) ? h : -l;
         m_l[x] = (side > 0) ? l : -h;
        }
      return n;
     }

   void              AddFlag(CGoldContext &ctx, const int t, const int side, const int n, const int k,
                             const double u0, const double us, const double l0, const double ls, const double low,
                             const double atr, const int length, const int kept)
     {
      if(m_c[k] > u0 + 0.1 * atr || m_c[k] < l0)
         return;
      int age = MathMin(60, MathMax(10, length));
      if(ls > us)
         age = (int)MathMin(age, MathFloor((u0 - l0) / (ls - us)));
      if(age < 1 || n - k > 150 || m_n[t] >= 60)
         return;
      int x = 60 * t + m_n[t];
      m_n[t]++;
      f_time[x] = ctx.Time(n - k, FlagTf(t));
      f_side[x] = side;
      f_shift[x] = n - k;
      f_age[x] = age;
      f_u0[x] = u0;
      f_us[x] = us;
      f_l0[x] = l0;
      f_ls[x] = ls;
      f_low[x] = low;
      f_atr[x] = atr;
      f_hit[x] = 0;
      f_line[x] = 0.0;
      f_over[x] = false;
      for(int i = 0; i < kept; i++)
         if(g_time[i] == f_time[x] && g_side[i] == side && MathAbs(g_u0[i] - u0) < 0.000001)
           {
            f_hit[x] = g_hit[i];
            f_line[x] = g_line[i];
            f_over[x] = g_over[i];
           }
     }

   // swing points of the bodies (a turn of one ATR), and the flags that the newest six of them form
   void              SearchSide(CGoldContext &ctx, const int t, const int side, const int kept)
     {
      int n = LoadBars(ctx, t, side);
      if(n == 0)
         return;
      int px[6];                       // the last six swing points, oldest first: bar and price
      double pv[6];
      for(int i = 0; i < 6; i++)
        {
         px[i] = 0;
         pv[i] = 0.0;
        }
      int found = 0;
      bool up = true;
      double ex = Top(0);
      int ei = 0;
      for(int k = 1; k < n; k++)
        {
         bool turned = false;
         if(up)
           {
            if(Top(k) >= ex)
              {
               ex = Top(k);
               ei = k;
              }
            else
               turned = (ex - Bottom(k) >= m_a[k]);
           }
         else
           {
            if(Bottom(k) <= ex)
              {
               ex = Bottom(k);
               ei = k;
              }
            else
               turned = (Top(k) - ex >= m_a[k]);
           }
         if(!turned)
            continue;
         for(int i = 0; i < 5; i++)
           {
            px[i] = px[i + 1];
            pv[i] = pv[i + 1];
           }
         px[5] = ei;
         pv[5] = ex;
         found++;
         bool last_high = up;
         up = !up;
         int j = ei + 1;
         for(int i = ei + 2; i <= k; i++)
            if(up ? Top(i) > Top(j) : Bottom(i) < Bottom(j))
               j = i;
         ei = j;
         ex = up ? Top(j) : Bottom(j);
         if(found < 6)
            continue;
         int hi = last_high ? 5 : 4;    // the last high, the last low; the ones before are two places earlier
         int lo = last_high ? 4 : 5;
         double a = m_a[k];
         double dh = pv[hi] - pv[hi - 2];
         double dl = pv[lo] - pv[lo - 2];
         if(dh > -0.5 * a || dl > -0.5 * a)
            continue;
         double us = dh / (px[hi] - px[hi - 2]);
         double ls = dl / (px[lo] - px[lo - 2]);
         double u0 = pv[hi] + us * (k - px[hi]);
         double l0 = pv[lo] + ls * (k - px[lo]);
         int first = MathMin(px[hi - 2], px[lo - 2]);
         double w0 = (u0 - us * (k - first)) - (l0 - ls * (k - first));
         double w1 = u0 - l0;
         double height = MathMax(pv[hi], pv[hi - 2]) - MathMin(pv[lo], pv[lo - 2]);
         if(height < 1.5 * a || w0 <= 0.0 || w1 <= 0.0 || w1 / w0 < 0.67 || w1 / w0 > 1.5)
            continue;
         double base = m_l[px[hi - 2]];
         for(int i = MathMax(px[hi - 2] - 20, 0); i < px[hi - 2]; i++)
            base = MathMin(base, m_l[i]);
         double pole = pv[hi - 2] - base;
         if(pole < 3.0 * a || pole < 1.5 * height)
            continue;
         AddFlag(ctx, t, side, n, k, u0, us, l0, ls, pv[lo], a, k - first, kept);
        }
     }

   void              Search(CGoldContext &ctx, const int t)
     {
      datetime newest = ctx.Time(1, FlagTf(t));
      if(newest == m_last[t])
         return;
      m_last[t] = newest;
      int kept = m_n[t];
      for(int i = 0; i < kept; i++)
        {
         int x = 60 * t + i;
         g_time[i] = f_time[x];
         g_side[i] = f_side[x];
         g_u0[i] = f_u0[x];
         g_hit[i] = f_hit[x];
         g_line[i] = f_line[x];
         g_over[i] = f_over[x];
        }
      m_n[t] = 0;
      SearchSide(ctx, t, -1, kept);
      SearchSide(ctx, t, 1, kept);
     }

   // finds the first M5 close beyond the upper line of flag x, up to the bar that just closed
   void              Walk(CGoldContext &ctx, const int t, const int x)
     {
      if(f_over[x] || f_hit[x] != 0)
         return;
      ENUM_TIMEFRAMES tf = FlagTf(t);
      int side = f_side[x];
      datetime from = (datetime)((long)f_time[x] + 60 * FlagMin(t));
      datetime closed_until = (datetime)((long)ctx.Time(1, tf) + 60 * FlagMin(t));
      int s = 1;
      while(s < 20000 && ctx.Time(s + 1) >= from)
         s++;
      if(ctx.Time(s) < from)
         return;
      int p = 1;                        // bars of the flag's timeframe after k
      for(; s >= 1; s--)
        {
         datetime now = ctx.Time(s);
         // the bar p that holds this M5 bar; every bar passed on the way has closed
         while(true)
           {
            int sh = f_shift[x] - p;     // shift of the bar p, 0 = the one that is still open
            if(sh < 1)
               break;
            bool inside = (sh > 1) ? now < ctx.Time(sh - 1, tf) : now < closed_until;
            if(inside)
               break;
            if(side * ctx.Close(sh, tf) < f_l0[x] + f_ls[x] * p - 0.5 * f_atr[x])
              {
               f_over[x] = true;         // it closed below the flag
               return;
              }
            p++;
           }
         if(p > f_age[x])
           {
            f_over[x] = true;
            return;
           }
         double line = f_u0[x] + f_us[x] * p;
         if(side * ctx.Close(s) > line + 0.1 * f_atr[x])
           {
            f_hit[x] = now;
            f_line[x] = line;
            return;
           }
        }
     }

   // weekday and server hour 02 .. 21
   bool              Hours(const datetime t)
     {
      MqlDateTime q;
      TimeToStruct(t, q);
      return q.day_of_week != 0 && q.day_of_week != 6 && q.hour >= 2 && q.hour <= 21;
     }

   // a flag of timeframe t and this side breaks on the M5 bar that just closed; low = the last low inside it.
   // A break within 4 bars of the last one at nearly the same line is the same break
   bool              Breaks(CGoldContext &ctx, const int t, const int side, double &low)
     {
      bool now = false;
      for(int i = 0; i < m_n[t]; i++)
        {
         int x = 60 * t + i;
         if(f_side[x] != side)
            continue;
         Walk(ctx, t, x);
         if(f_hit[x] == ctx.bar_time)
            now = true;
        }
      if(!now)
         return false;
      double near = 0.5 * ctx.Atr(14, 1, FlagTf(t));
      datetime seen = 0;                // the last break that counted
      double seen_line = 0.0;
      datetime done = 0;                // the breaks are taken by time, then by the low
      double done_low = 0.0;
      while(true)
        {
         int b = -1;
         for(int i = 0; i < m_n[t]; i++)
           {
            int x = 60 * t + i;
            if(f_side[x] != side || f_hit[x] == 0)
               continue;
            if(f_hit[x] < done || (f_hit[x] == done && f_low[x] <= done_low))
               continue;
            if(b < 0 || f_hit[x] < f_hit[b] || (f_hit[x] == f_hit[b] && f_low[x] < f_low[b]))
               b = x;
           }
         if(b < 0)
            return false;
         done = f_hit[b];
         done_low = f_low[b];
         if(!Hours(done))
            continue;
         if(seen != 0 && MathAbs(f_line[b] - seen_line) <= near)
           {
            int bars = 0;               // M5 bars between the two
            int s = 1;
            while(s < 20000 && ctx.Time(s) > done)
               s++;
            while(bars < 4 * FlagMin(t) / 5 && ctx.Time(s + bars) > seen)
               bars++;
            if(bars < 4 * FlagMin(t) / 5)
               continue;
           }
         seen = done;
         seen_line = f_line[b];
         if(done == ctx.bar_time)
           {
            low = done_low;
            return true;
           }
        }
      return false;
     }

   // true when the M15 bar that just closed is the first of today's bars from 09:00 on that closed beyond the level
   bool              FirstToday(CGoldContext &ctx, const double level, const int dir)
     {
      if(dir * (ctx.Close(1, PERIOD_M15) - level) <= 0.0)
         return false;
      long day = (long)ctx.bar_time / 86400;
      for(int s = 2; s < 100; s++)
        {
         long t = (long)ctx.Time(s, PERIOD_M15);
         if(t / 86400 != day || t % 86400 < 9 * 3600)
            break;
         if(dir * (ctx.Close(s, PERIOD_M15) - level) > 0.0)
            return false;
        }
      return true;
     }

   void              Fill(GoldIntent &intent, const int dir, const double sl, const double tp, const int minutes)
     {
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = sl;
      intent.tp_dist = tp;
      intent.max_hold_min = minutes;
      intent.conviction = 1.0;
     }

public:
                     CGoldRarePool(void)
     {
      m_be = 0.0;
      m_pos_time = 0;
      m_armed = false;
      for(int t = 0; t < 4; t++)
        {
         m_last[t] = 0;
         m_n[t] = 0;
        }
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

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      for(int t = 0; t < 4; t++)
         Search(ctx, t);
      if(ctx.position != 0)
         return;
      if((long)ctx.server_time - (long)ctx.bar_time > 900)     // the first tick after a pause: the signal is old
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(!Hours(ctx.bar_time))
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      double c1 = ctx.Close(1);
      double dh = ctx.High(1, PERIOD_D1);
      double dl = ctx.Low(1, PERIOD_D1);
      double dc = ctx.Close(1, PERIOD_D1);
      if(c1 <= 0.0 || dc <= 0.0 || dh <= dl)
         return;
      if(b.hour == 2 && b.min == 10)
        {
         // 1. the morning after a big day that closed near its end
         double before = ctx.Atr(14, 2, PERIOD_D1);
         double place = (dc - dl) / (dh - dl);
         if(before > 0.0 && dh - dl > 1.3 * before && (place > 0.75 || place < 0.25))
           {
            Fill(intent, (place > 0.75) ? 1 : -1, 1.5 * atr, 4.0 * atr, 1440);
            return;
           }
         // 2. Monday after a week that went far
         double past = ctx.Close(481, PERIOD_M15);
         double day_atr = ctx.Atr(14, 1, PERIOD_D1);
         if(b.day_of_week == 1 && past > 0.0 && day_atr > 0.0 && MathAbs(c1 - past) > 1.5 * day_atr)
           {
            Fill(intent, (c1 > past) ? 1 : -1, 0.75 * atr, 8.0 * atr, 4320);
            return;
           }
        }
      // 3. a flag breaks
      for(int t = 0; t < 4; t++)
         for(int side = -1; side < 2; side += 2)
           {
            double low = 0.0;
            if(!Breaks(ctx, t, side, low))
               continue;
            double sl = side * c1 - low + 0.1 * atr;
            sl = MathMin(4.0 * atr, MathMax(0.5 * atr, sl));
            Fill(intent, side, sl, 2.0 * sl, 4320);
            return;
           }
      // 4. three days the same way, each wider than the one before, and the middle of the third gives way
      if(b.min % 15 == 10 && b.hour >= 9 && b.hour <= 20)
        {
         double move = dc - ctx.Open(1, PERIOD_D1);
         int run = (move > 0.0) ? 1 : ((move < 0.0) ? -1 : 0);
         if(run == 0)
            return;
         double wide = dh - dl;
         for(int s = 2; s < 4; s++)
           {
            double w = ctx.High(s, PERIOD_D1) - ctx.Low(s, PERIOD_D1);
            if(w >= wide || run * (ctx.Close(s, PERIOD_D1) - ctx.Open(s, PERIOD_D1)) <= 0.0)
               return;
            wide = w;
           }
         if(FirstToday(ctx, (dh + dl) / 2.0, -run))
            Fill(intent, -run, 1.5 * atr, 4.0 * atr, 1440);
        }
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
  };
