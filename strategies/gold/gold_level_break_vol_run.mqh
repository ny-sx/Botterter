/* botterter-gold
NAME: gold_level_break_vol_run
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  The entries, stop (1.5 ATR) and break-even exit (75 % of the way to the target, then back at the entry + 0.05 x the
  stop distance) of gold_level_break_vol_be75, with one change after the entry: run = 1 lets a winner run. Classic
  idea: a volume-confirmed break that reaches its target is a trend day in the making, so part of the profit is locked
  in and the rest of the move is given room. At the old target (2 ATR) the trade stays open for +1 stop distance more
  (3.5 ATR); it is closed when it falls back half a stop distance behind the old target, or 60 minutes after reaching
  it. Not reached within 120 minutes: closed, as today. run = 0 is gold_level_break_vol_be75 unchanged.
  Human request 2026-12-24 (react to how the price moves after the entry). Interactive study on the fixed entries of
  the 10 forward modules (XM GOLD# M1 2024-01 .. 2026-09-23, costs included; wiki/fx_gold/early_exit_20261224.md):
  no early loss cut and no early profit taking helped; letting winners run improved both R and drawdown only here
  (+154 -> +179 R, drawdown 11.3 -> 10.0 R; newest year +46 -> +55 R, 90 % interval of that gain -8 .. +22 R). M1 bars
  flatter far targets, so the tester decides with three rules fixed beforehand on that page. Not to run beside
  gold_level_break_vol_be75 (the same trades). The locked part comes from the EA (OnTickManage); the server-side stop
  stays at the first distance.
PARAMS:
  run: {default: 1, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakVolRun : public CGoldSignal
  {
private:
   double            m_vol;
   double            m_run;           // 1 = a trade that reaches the target of 2 ATR runs on (0 = closed there)
   datetime          m_pos_time;      // the trade the state below belongs to
   bool              m_armed;         // 75 % of the way was reached: the break-even exit is on
   datetime          m_hit_time;      // when the target of 2 ATR was reached (0 = not yet)
   int               m_h_e50;

   // the latest H1 5-bar fractal high (want_high) or low whose two right-hand bars have closed (shift >= 3)
   double            Fractal(CGoldContext &ctx, const bool want_high)
     {
      for(int j = 3; j < 500; j++)
        {
         if(want_high)
           {
            double v = ctx.High(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v > ctx.High(j - 1, PERIOD_H1) && v > ctx.High(j - 2, PERIOD_H1) &&
               v > ctx.High(j + 1, PERIOD_H1) && v > ctx.High(j + 2, PERIOD_H1))
               return v;
           }
         else
           {
            double v = ctx.Low(j, PERIOD_H1);
            if(v <= 0.0)
               return 0.0;
            if(v < ctx.Low(j - 1, PERIOD_H1) && v < ctx.Low(j - 2, PERIOD_H1) &&
               v < ctx.Low(j + 1, PERIOD_H1) && v < ctx.Low(j + 2, PERIOD_H1))
               return v;
           }
        }
      return 0.0;
     }

   // tick volume of the last closed bar divided by the median of the last 288 closed bars (0 when unknown)
   double            VolumeRatio(CGoldContext &ctx)
     {
      double v[];
      if(ArrayResize(v, 288) != 288)
         return 0.0;
      for(int j = 0; j < 288; j++)
        {
         v[j] = (double)ctx.Volume(j + 1);
         if(v[j] <= 0.0)
            return 0.0;
        }
      double last = v[0];
      ArraySort(v);
      double med = 0.5 * (v[143] + v[144]);
      if(med <= 0.0)
         return 0.0;
      return last / med;
     }

public:
                     CGoldLevelBreakVolRun(void)
     {
      m_vol = 1.5;
      m_run = 1.0;
      m_pos_time = 0;
      m_armed = false;
      m_hit_time = 0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "run")
        {
         m_run = value;
         return m_run == 0.0 || m_run == 1.0;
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
      double o = ctx.Open(1);
      double h = ctx.High(1);
      double l = ctx.Low(1);
      double c = ctx.Close(1);
      double pc = ctx.Close(2);
      if(o <= 0.0 || pc <= 0.0)
         return;
      // (a) round $50
      double up = MathCeil(o / 50.0) * 50.0;
      double dn = MathFloor(o / 50.0) * 50.0;
      bool buy = (o < up && h >= up && c > up + 0.3 * atr);
      bool sell = (o > dn && l <= dn && c < dn - 0.3 * atr);
      // (b) the latest confirmed H1 fractal high / low
      double sh = Fractal(ctx, true);
      double sl = Fractal(ctx, false);
      if(sh > 0.0 && c > sh && pc <= sh)
         buy = true;
      if(sl > 0.0 && c < sl && pc >= sl)
         sell = true;
      int dir = buy ? 1 : (sell ? -1 : 0);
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
      if(VolumeRatio(ctx) <= m_vol)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = (m_run > 0.0) ? 3.5 * atr : 2.0 * atr;
      intent.max_hold_min = (m_run > 0.0) ? 180 : 120;
      intent.conviction = 1.0;
     }

   virtual void      OnTickManage(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position == 0)
         return;
      if(ctx.position_time != m_pos_time)
        {
         m_pos_time = ctx.position_time;
         m_armed = false;
         m_hit_time = 0;
        }
      double tp = ctx.position * (ctx.position_tp - ctx.position_price);
      double sl = ctx.position * (ctx.position_price - ctx.position_sl);
      if(tp <= 0.0 || sl <= 0.0)
         return;
      double gain = (ctx.position > 0) ? ctx.bid - ctx.position_price : ctx.position_price - ctx.ask;
      double t1 = tp;                              // the target of 2 ATR
      if(m_run > 0.0)
        {
         t1 = tp - 0.3 * (tp + sl);                // stop to target = 1.5 + 3.5 = 5 ATR; the old target is 1.5 ATR nearer
         if(m_hit_time == 0 && gain >= t1)
            m_hit_time = ctx.server_time;
         if(m_hit_time > 0)
           {
            if(gain <= t1 - 0.5 * sl || ctx.server_time - m_hit_time >= 60 * 60)
               intent.action = BG_CLOSE;
            return;
           }
         if(ctx.server_time - ctx.position_time >= 120 * 60)
           {
            intent.action = BG_CLOSE;
            return;
           }
        }
      if(gain >= 0.75 * t1)
         m_armed = true;
      else
         if(m_armed && gain <= 0.05 * sl)
            intent.action = BG_CLOSE;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
