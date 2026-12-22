/* botterter-gold
NAME: gold_psar_vol
TIMEFRAME: M15
FAMILY: gold_trend
RATIONALE: >
  Wilder's Parabolic SAR (0.02 / 0.2) reversal on M15, taken only in the direction of the H4 trend (H4 close vs its
  EMA50) and only when the reversal bar carries more tick volume than usual (M15 tick count > vol x the median of
  the last 96 closed M15 bars, one day). Classic method: a SAR flip marks the end of a counter-move; most flips are
  noise in a range, so the classic use is to take only the flips that rejoin the larger trend. The volume condition
  is what the lane has learned about gold: moves carried by participation continue (gold_level_break_vol passed
  the gate and runs forward), the same triggers on normal volume lose. Why GOLD: its intraday swings inside an H4
  trend are large against the KIWAMI spread (M5 ATR about 22 spreads in 2026), and the London / New York flows show
  up as tick-volume bursts.
  Python (research/gold_screen_20261222e.py, f.py, g.py; XM GOLD# M1 2024-01 .. 2026-09-22, entry at the next M1
  open, bar spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes: without volume
  2,303 trades +33 R PF 1.03; with H4 and volume > 1.2: 1,032 trades +58.6 R PF 1.13 (halves -1 / -0 / +10 / +22 /
  +24 / +3; since 2026-03-26 +23.0 R / 166, 1.3 a day; newest 180 days PF 1.33); volume > 1.5: 597 trades +61 R PF
  1.24 but only 0.6 a day since 2026-03 (the gate's 90-day holdout needs >= 50 trades, and gate job 8 failed on 19),
  so the grid keeps vol at 1.2. Without the H4 filter it loses (-43 R). Only 26 % of its signals fall in the same or
  the previous M15 bar as a gold_level_break_vol signal; the rest is +20.8 R / 444.
  Built in research run gold-20261222-100107.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position: SAR(1) below Low(1) and SAR(2) above
  High(2) (flip up; mirror for down), H4 close above (below) its EMA50, tick volume of bar 1 > vol x the median of
  bars 1 .. 96. Stop sl x ATR(14), target 2 ATR, at most 180 minutes.
PARAMS:
  vol: {default: 1.2, grid: [1.2]}
  sl: {default: 1.5, grid: [1.5, 1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldPsarVol : public CGoldSignal
  {
private:
   double            m_vol;
   double            m_sl;
   int               m_h_sar;
   int               m_h_e50;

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
                     CGoldPsarVol(void)
     {
      m_vol = 1.2;
      m_sl = 1.5;
      m_h_sar = INVALID_HANDLE;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "vol")
        {
         m_vol = value;
         return true;
        }
      if(key == "sl")
        {
         m_sl = value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_sar = iSAR(ctx.Symbol(), PERIOD_M15, 0.02, 0.2);
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H4, 50, 0, MODE_EMA, PRICE_CLOSE);
      return (m_h_sar != INVALID_HANDLE && m_h_e50 != INVALID_HANDLE);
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
      double s1 = ctx.Buffer(m_h_sar, 0, 1);
      double s2 = ctx.Buffer(m_h_sar, 0, 2);
      if(s1 == EMPTY_VALUE || s2 == EMPTY_VALUE || s1 <= 0.0 || s2 <= 0.0)
         return;
      double h1 = ctx.High(1);
      double l1 = ctx.Low(1);
      double h2 = ctx.High(2);
      double l2 = ctx.Low(2);
      if(h1 <= 0.0 || l2 <= 0.0)
         return;
      int dir = 0;
      if(s1 < l1 && s2 > h2)
         dir = 1;
      else
         if(s1 > h1 && s2 < l2)
            dir = -1;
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
      intent.sl_dist = m_sl * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 180;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_sar != INVALID_HANDLE)
         IndicatorRelease(m_h_sar);
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
