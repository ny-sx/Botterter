/* botterter-gold
NAME: gold_level_break_vol_x
TIMEFRAME: M5
FAMILY: gold_breakout
RATIONALE: >
  The entries of gold_level_break_vol (in the forward demo, strong gate evidence: walk-forward +80.6 R, DSR 0.86,
  5 of 6 windows) with better exits. Interactive study 2026-12-23 (research/gold_exit_study_20261223.py, XM GOLD#
  M1 2024-01 .. 2026-09-23, the research cut; next M1 open, bar spread + 0.05, US release windows out), the same
  1,357 signals: today's exit (stop 1.5 ATR, target 2, 120 min) 1,044 trades +156 R, 0.150 R a trade, PF 1.30;
  stop 1.0 / target 2 / 120 min 1,107 trades +202 R (0.182); stop 1.0 / target 3 / 240 min 1,077 trades +226 R
  (0.210); stop 1.5 / trailing 2.5 ATR / 600 min 984 trades +171 R (0.174, PF 1.33); stop 1.5 / target 6 / 360 min
  952 trades +202 R (0.212). Every half year positive for the stop-1.0 exits except 2026H2 (about 0, like today's
  exit). Why: a volume-confirmed break either runs or fails quickly, so a tighter stop costs little and a longer
  holding time lets the runners pay (the target of 2 ATR cut the best trades). The newest three months (2026-06-24 ..
  09-23, about 100 trades) are about 0 for every exit, so they cannot rank them: the four exits are the grid and the
  gate's walk-forward picks one per window. Not to run beside gold_level_break_vol: it repeats the same trades;
  if it passes with strong evidence the human retires gold_level_break_vol (human decision 2026-12-23, roadmap
  wiki/fx_gold/roadmap_20261223.md). Entry rule unchanged (vol 1.5).
  Exits (exit): 0 = stop 1.0 ATR, target 2 ATR, 120 min; 1 = stop 1.0, target 3, 240 min; 2 = stop 1.5, trailing
  2.5 ATR (target 8 ATR as a far cap), 600 min; 3 = stop 1.5, target 6, 360 min.
PARAMS:
  exit: {default: 1, grid: [0, 1, 2, 3]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldLevelBreakVolX : public CGoldSignal
  {
private:
   double            m_vol;
   int               m_exit;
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
                     CGoldLevelBreakVolX(void)
     {
      m_vol = 1.5;
      m_exit = 1;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "exit")
        {
         m_exit = (int)MathRound(value);
         return m_exit >= 0 && m_exit <= 3;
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
      intent.conviction = 1.0;
      if(m_exit == 0)
        {
         intent.sl_dist = 1.0 * atr;
         intent.tp_dist = 2.0 * atr;
         intent.max_hold_min = 120;
        }
      else if(m_exit == 1)
        {
         intent.sl_dist = 1.0 * atr;
         intent.tp_dist = 3.0 * atr;
         intent.max_hold_min = 240;
        }
      else if(m_exit == 2)
        {
         intent.sl_dist = 1.5 * atr;
         intent.tp_dist = 8.0 * atr;
         intent.trail_dist = 2.5 * atr;
         intent.max_hold_min = 600;
        }
      else
        {
         intent.sl_dist = 1.5 * atr;
         intent.tp_dist = 6.0 * atr;
         intent.max_hold_min = 360;
        }
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
