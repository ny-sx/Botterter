/* botterter-gold
NAME: gold_hour_orb
TIMEFRAME: M15
FAMILY: gold_session
RATIONALE: >
  An hourly opening-range breakout: the first M15 bar of every server hour sets a range, and a later M15 bar of the
  same hour that closes more than 0.2 ATR beyond it, with tick volume above vol x its one-day median and in the
  direction of the H4 trend (H4 close vs EMA50), is followed. Classic method: the opening-range breakout (Crabel)
  applied to each hour instead of once a day, because gold's flows restart at the top of the hour (London, COMEX,
  New York and the fixes all key on round times) and the lane's once-a-day session ideas cannot reach the gate's
  50 trades in 90 days. Why GOLD: hourly ranges of several dollars against a ~$0.2 KIWAMI spread.
  Python (research/gold_screen_20261222l.py, n.py, o.py; XM GOLD# M1 2024-01 .. 2026-09-24, entry at the next M1
  open, bar spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 120 minutes: vol 1.0: 2,054
  trades +58.2 R PF 1.07 (halves +22 / -17 / -4 / +16 / +32 / +9; since 2026-03-26 +19.0 R / 358, 2.8 a day);
  vol 1.2: 1,471 trades +26.8 R (since 2026-03-26 +13.7 R / 240); vol 1.5: 850 trades +42.3 R; without volume
  +2 R. Random M15 bars with volume > 1.0 in the H4 direction (3 placebos of the same size): -27 / +14 / +3 R, so
  the range break adds to "H4 + volume". Caveat: the part outside gold_psar_vol / gold_level_break_vol bars is
  only +9 R / 1,616 (+25 R in 2026H1), so much of its edge is shared with modules already on the forward demo.
  Built in research run gold-20261222-160107.
  Signal on a closed M15 bar that is not the first of its hour, server hours 02 .. 21, weekdays, one position:
  the hour's first M15 bar (open time = the hour) has high H0 and low L0; Close(1) > H0 + 0.2 ATR(14) and
  Close(2) <= H0 (mirror for sells); M15 tick volume of bar 1 > vol x the median of bars 1 .. 96; H4 close above
  (below) its EMA50. Stop 1.5 ATR(14), target 2 ATR, at most 120 minutes.
PARAMS:
  vol: {default: 1.0, grid: [1.0, 1.2]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldHourOrb : public CGoldSignal
  {
private:
   double            m_vol;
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
                     CGoldHourOrb(void)
     {
      m_vol = 1.0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "vol")
        {
         m_vol = value;
         return true;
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
      if(b.min == 0)
         return;
      // the hour's first M15 bar: shift 1 + min / 15, checked by its open time
      int k = 1 + b.min / 15;
      datetime hour_start = ctx.bar_time - b.min * 60;
      if(ctx.Time(k) != hour_start)
         return;
      double h0 = ctx.High(k);
      double l0 = ctx.Low(k);
      double atr = ctx.Atr(14, 1);
      double c1 = ctx.Close(1);
      double c2 = ctx.Close(2);
      if(atr <= 0.0 || h0 <= 0.0 || l0 <= 0.0 || c1 <= 0.0 || c2 <= 0.0)
         return;
      int dir = 0;
      if(c1 > h0 + 0.2 * atr && c2 <= h0)
         dir = 1;
      else
         if(c1 < l0 - 0.2 * atr && c2 >= l0)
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
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 2.0 * atr;
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
