/* botterter-gold
NAME: gold_macd_vol
TIMEFRAME: M15
FAMILY: gold_trend
RATIONALE: >
  Appel's MACD(12, 26, 9) histogram turning through zero on M15 (momentum turning back up / down), taken only in the
  direction of the H4 trend (H4 close vs its EMA50) and only when the turning bar carries more tick volume than
  usual (M15 tick count > vol x the median of the last 96 closed M15 bars). Classic method: the histogram flip marks
  the end of a counter-swing; inside a larger trend the flips that rejoin it are the useful ones, and gold's
  London / New York participation shows up as tick-volume bursts (the lane's finding: triggers on high volume
  continue, the same triggers on normal volume do not; gold_level_break_vol passed the gate on that). Why GOLD: its
  intraday swings inside an H4 trend are large against the KIWAMI spread (M5 ATR about 22 spreads in 2026).
  Python (research/gold_screen_20261222i.py, k.py; XM GOLD# M1 2024-01 .. 2026-09-22, entry at the next M1 open,
  bar spread + 0.05, US release windows out), stop 1.5 ATR(14), target 2 ATR, 180 minutes: without volume 1,955
  trades -2 R; with H4 and volume > 1.2: 822 trades +45.4 R PF 1.13 (halves +3 / -5 / +17 / +9 / +16 / +6; since
  2026-03-26 +13.9 R / 144, 1.1 a day; newest 180 days PF 1.21). It is the same "H4 trend + volume-confirmed M15
  trigger" finding as gold_psar_vol (gated in the same run, job 10), but only 24-30 % of the signals coincide with
  the PSAR ones, so it is mostly a different set of trades. A vote over PSAR / MACD / Keltner / Donchian triggers did
  not beat the single triggers (vote >= 2: +62 R / 1,383, avg +0.045 R), so no conviction from agreement.
  Built in research run gold-20261222-100107.
  Signal on a closed M15 bar, server hours 02 .. 21, weekdays, one position: MACD = EMA12 - EMA26 of closes, signal
  = EMA9 of MACD (exponential, computed over the last 150 bars), histogram(1) > 0 >= histogram(2) (buy; mirror for
  sell), H4 close above (below) its EMA50, tick volume of bar 1 > vol x the median of bars 1 .. 96. Stop sl x
  ATR(14), target 2 ATR, at most 180 minutes.
PARAMS:
  vol: {default: 1.2, grid: [1.2]}
  sl: {default: 1.5, grid: [1.5, 1.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldMacdVol : public CGoldSignal
  {
private:
   double            m_vol;
   double            m_sl;
   int               m_h_f;
   int               m_h_s;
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
                     CGoldMacdVol(void)
     {
      m_vol = 1.2;
      m_sl = 1.5;
      m_h_f = INVALID_HANDLE;
      m_h_s = INVALID_HANDLE;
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
      m_h_f = iMA(ctx.Symbol(), PERIOD_M15, 12, 0, MODE_EMA, PRICE_CLOSE);
      m_h_s = iMA(ctx.Symbol(), PERIOD_M15, 26, 0, MODE_EMA, PRICE_CLOSE);
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H4, 50, 0, MODE_EMA, PRICE_CLOSE);
      return (m_h_f != INVALID_HANDLE && m_h_s != INVALID_HANDLE && m_h_e50 != INVALID_HANDLE);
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
      // exponential signal line over the last 150 closed bars (the seed's weight is 0.8^150)
      double sig = 0.0;
      double h1 = 0.0, h2 = 0.0;
      for(int j = 150; j >= 1; j--)
        {
         double f = ctx.Buffer(m_h_f, 0, j);
         double s = ctx.Buffer(m_h_s, 0, j);
         if(f == EMPTY_VALUE || s == EMPTY_VALUE || f <= 0.0 || s <= 0.0)
            return;
         double m = f - s;
         if(j == 150)
            sig = m;
         else
            sig += 0.2 * (m - sig);
         if(j == 2)
            h2 = m - sig;
         if(j == 1)
            h1 = m - sig;
        }
      int dir = 0;
      if(h1 > 0.0 && h2 <= 0.0)
         dir = 1;
      else
         if(h1 < 0.0 && h2 >= 0.0)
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
      if(m_h_f != INVALID_HANDLE)
         IndicatorRelease(m_h_f);
      if(m_h_s != INVALID_HANDLE)
         IndicatorRelease(m_h_s);
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
