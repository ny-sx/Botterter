/* botterter-gold
NAME: gold_ichimoku_tk
TIMEFRAME: M15
FAMILY: gold_trend
RATIONALE: >
  Ichimoku Kinko Hyo (Hosoda): the tenkan-sen (9) crossing the kijun-sen (26) while price closes outside the cloud
  (senkou spans A / B plotted 26 bars ahead) is the classic "strong" signal, taken here on M15 and only in the
  direction of the H4 trend (last closed H4 close vs its EMA50). Why GOLD: gold trends for hours inside a session
  and its M15 swings are large against the KIWAMI spread; the cloud keeps the cross out of ranges. No tick-volume
  condition (unlike the lane's other trend modules): with volume > 1.2 it trades only 0.5 a day, too few for the
  gate's 90-day holdout.
  Python (research/gold_screen_20261222l.py, m.py, n.py; XM GOLD# M1 2024-01 .. 2026-09-24, entry at the next M1
  open, bar spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes: 680 trades
  (0.97 a day) +35.3 R PF 1.12, every half year positive (+5 / +10 / +1 / +2 / +14 / +3); since 2026-03-26
  +11.8 R / 123; target 3 ATR / 240 minutes +40.5 R (newest 180 days +18 R PF 1.35). Without the H4 filter ~0
  (+2 R), without the cloud +24 R (newest 180 days -8 R), M5 version -35 R. Caveat: random M15 bars in the H4
  direction (3 placebos of the same size) gave -21 / -1 / +26 R, so the edge over "just follow H4" is small
  (about 1.5 sigma), and most of it came on Tuesdays (+24 R); London hours lost (-19 R) - not filtered (seen after
  the fact). Only 54 of 718 signals share a bar with gold_psar_vol.
  Built in research run gold-20261222-160107.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position: tenkan(1) > kijun(1) and
  tenkan(2) <= kijun(2) (mirror for sells), Close(1) above both spans (below both), H4 close above (below) EMA50.
  Stop 1.5 ATR(14), target tp x ATR, at most 180 minutes (240 when tp > 2.5).
PARAMS:
  tp: {default: 2.0, grid: [2.0, 3.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldIchimokuTk : public CGoldSignal
  {
private:
   double            m_tp;
   int               m_h_e50;

   // midpoint of the highest high and lowest low of `count` closed bars starting at `shift`
   double            Mid(CGoldContext &ctx, const int count, const int shift)
     {
      double hi = ctx.Highest(count, shift);
      double lo = ctx.Lowest(count, shift);
      if(hi <= 0.0 || lo <= 0.0)
         return 0.0;
      return 0.5 * (hi + lo);
     }

public:
                     CGoldIchimokuTk(void)
     {
      m_tp = 2.0;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "tp")
        {
         m_tp = value;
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
      double atr = ctx.Atr(14, 1);
      if(atr <= 0.0)
         return;
      double t1 = Mid(ctx, 9, 1);
      double t2 = Mid(ctx, 9, 2);
      double k1 = Mid(ctx, 26, 1);
      double k2 = Mid(ctx, 26, 2);
      // the cloud at bar 1 was computed 26 bars earlier (shift 27)
      double ta = Mid(ctx, 9, 27);
      double ka = Mid(ctx, 26, 27);
      double sb = Mid(ctx, 52, 27);
      if(t1 <= 0.0 || t2 <= 0.0 || k1 <= 0.0 || k2 <= 0.0 || ta <= 0.0 || ka <= 0.0 || sb <= 0.0)
         return;
      double sa = 0.5 * (ta + ka);
      double top = MathMax(sa, sb);
      double bot = MathMin(sa, sb);
      double c1 = ctx.Close(1);
      if(c1 <= 0.0)
         return;
      int dir = 0;
      if(t1 > k1 && t2 <= k2 && c1 > top)
         dir = 1;
      else
         if(t1 < k1 && t2 >= k2 && c1 < bot)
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
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = m_tp * atr;
      intent.max_hold_min = (m_tp > 2.5) ? 240 : 180;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
