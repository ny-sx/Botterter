/* botterter-gold
NAME: gold_trend_pullback
TIMEFRAME: M5
FAMILY: gold_trend
RATIONALE: >
  Classic trend pullback ("buy the dip in an uptrend"): the higher timeframe sets the direction, the short timeframe
  times the entry after a pause. Gold in 2024 .. 2026 trends for days at a time on central-bank and ETF flows, and
  intraday dips inside such a trend are bought by the same flows. Direction: H1 close above its EMA(50) and that EMA
  rising over the last 5 hours (short: the mirror). Entry on M5 during the liquid hours 10:00 .. 20:00 server time
  (London and New York, where the spread is small against the M5 range): the price was on the trend side of the M5
  EMA(20) four bars ago, the last closed bar dipped to the EMA (low at or below it for a long) and closed back on the
  trend side with a body in the trend direction. Stop atr_sl x M5 ATR(14), target rr x the stop, at most 120 minutes,
  one position at a time and no new entry within 30 minutes of the last one. Bars whose ATR is below five median
  spreads are skipped (the spread would eat the move).
PARAMS:
  atr_sl: {default: 1.5, grid: [1.0, 1.5]}
  rr: {default: 1.5, grid: [1.5, 2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldTrendPullback : public CGoldSignal
  {
private:
   double            m_atr_sl;
   double            m_rr;
   int               m_h_h1;
   int               m_h_m5;
   datetime          m_last_entry;

public:
                     CGoldTrendPullback(void)
     {
      m_atr_sl = 1.5;
      m_rr = 1.5;
      m_h_h1 = INVALID_HANDLE;
      m_h_m5 = INVALID_HANDLE;
      m_last_entry = 0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "atr_sl")
        {
         m_atr_sl = value;
         return true;
        }
      if(key == "rr")
        {
         m_rr = value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_h1 = iMA(ctx.Symbol(), PERIOD_H1, 50, 0, MODE_EMA, PRICE_CLOSE);
      m_h_m5 = iMA(ctx.Symbol(), ctx.Timeframe(), 20, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_h1 != INVALID_HANDLE && m_h_m5 != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      MqlDateTime b;
      TimeToStruct(ctx.bar_time, b);
      if(b.day_of_week == 0 || b.day_of_week == 6)
         return;
      int hm = b.hour * 100 + b.min;
      if(hm < 1000 || hm >= 2000)
         return;
      if(m_last_entry > 0 && ctx.bar_time - m_last_entry < 1800)
         return;
      double e1 = ctx.Buffer(m_h_h1, 0, 1);
      double e6 = ctx.Buffer(m_h_h1, 0, 6);
      double hc = ctx.Close(1, PERIOD_H1);
      double m1 = ctx.Buffer(m_h_m5, 0, 1);
      double m4 = ctx.Buffer(m_h_m5, 0, 4);
      if(e1 == EMPTY_VALUE || e6 == EMPTY_VALUE || m1 == EMPTY_VALUE || m4 == EMPTY_VALUE || hc <= 0.0)
         return;
      double atr = ctx.Atr(14);
      double spr = MathMax(ctx.spread_median, ctx.spread);
      if(atr <= 0.0 || atr < 5.0 * spr)
         return;
      double o = ctx.Open(1);
      double h = ctx.High(1);
      double l = ctx.Low(1);
      double c = ctx.Close(1);
      double c4 = ctx.Close(4);
      int dir = 0;
      if(hc > e1 && e1 > e6 && c4 > m4 && l <= m1 && c > m1 && c > o)
         dir = 1;
      else
         if(hc < e1 && e1 < e6 && c4 < m4 && h >= m1 && c < m1 && c < o)
            dir = -1;
      if(dir == 0)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = m_atr_sl * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 120;
      intent.conviction = 1.0;
      m_last_entry = ctx.bar_time;
     }

   virtual void      Deinit(void)
     {
      if(m_h_h1 != INVALID_HANDLE)
         IndicatorRelease(m_h_h1);
      if(m_h_m5 != INVALID_HANDLE)
         IndicatorRelease(m_h_m5);
     }
  };
