/* botterter-gold
NAME: gold_trend_extension
TIMEFRAME: M15
FAMILY: gold_trend
RATIONALE: >
  The other side of the human's comment #3 (2026-12-21: "1m and 5m RSI and MA deviation show the overshoot; very
  sudden moves, or spots where a breakout is technically likely, I skip"). The moves a discretionary fader skips
  are the ones that keep running: on XM's GOLD# M1 bars (2024-01 .. 2026-07) a plain fade of an M15 close more than
  2 ATR from EMA(20) lost even before costs, and following it in the direction of the hour chart won. Classic method:
  Keltner-channel / volatility breakout in the direction of the higher-timeframe trend. Why GOLD: gold trends for
  hours inside a session (stop runs and liquidation flows extend), its spread (about 0.2 USD) is small against the
  M15 ATR (2-6 USD in 2025-26), so a 1.5 ATR stop pays under 0.05 R in costs. Signal: the first closed M15 bar whose
  close is more than k ATR(14, simple mean) beyond EMA(20), in the direction of H1 close vs H1 EMA(50) (trend = 1 also
  requires H1 EMA(50) beyond EMA(200)). Stop 1.5 ATR, target 2 ATR, at most 240 minutes, server hours 02 .. 21 (bar
  open), weekdays. Python exploration (next M1 open, bar spread + 0.05, US release windows out), stop 1.5 / target 2:
  k 2.0 1,377 trades +62 R PF 1.09; trend 1 867 trades +65 R PF 1.15; k 1.75 1,618 / +71 R; every half year from
  2024H2 positive, 2024H1 negative (-17 .. -27 R). The same entries at fixed clock times in the trend direction:
  -0.01 .. -0.02 R per trade, so the trigger adds about 0.05 R.
  Version note: v69e802841f69 had the same logic; the worker's journal scan (13:15:47) ran while its recorded test
  t202612210412478b5d was still in the tester and tainted it, so it could not be gated. This copy differs only by this
  note (tester results of v69e802841f69: 2025H2 164 trades +30.6 R, 2024H1 173 trades -13.0 R, 2026H1 k 1.75 trend 0
  247 trades +10.6 R).
PARAMS:
  k: {default: 2.0, grid: [1.75, 2.0]}
  trend: {default: 1, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldTrendExtension : public CGoldSignal
  {
private:
   double            m_k;
   int               m_trend;
   int               m_h_ema;
   int               m_h_e50;
   int               m_h_e200;

public:
                     CGoldTrendExtension(void)
     {
      m_k = 2.0;
      m_trend = 1;
      m_h_ema = INVALID_HANDLE;
      m_h_e50 = INVALID_HANDLE;
      m_h_e200 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "k")
        {
         m_k = value;
         return true;
        }
      if(key == "trend")
        {
         m_trend = (int)value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_ema = iMA(ctx.Symbol(), ctx.Timeframe(), 20, 0, MODE_EMA, PRICE_CLOSE);
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H1, 50, 0, MODE_EMA, PRICE_CLOSE);
      m_h_e200 = iMA(ctx.Symbol(), PERIOD_H1, 200, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_ema != INVALID_HANDLE && m_h_e50 != INVALID_HANDLE && m_h_e200 != INVALID_HANDLE;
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
      double atr1 = ctx.Atr(14, 1);
      double atr2 = ctx.Atr(14, 2);
      double e1 = ctx.Buffer(m_h_ema, 0, 1);
      double e2 = ctx.Buffer(m_h_ema, 0, 2);
      if(atr1 <= 0.0 || atr2 <= 0.0 || e1 == EMPTY_VALUE || e2 == EMPTY_VALUE)
         return;
      double z1 = (ctx.Close(1) - e1) / atr1;
      double z2 = (ctx.Close(2) - e2) / atr2;
      int dir = 0;
      if(z1 > m_k && z2 <= m_k)
         dir = 1;
      else
         if(z1 < -m_k && z2 >= -m_k)
            dir = -1;
      if(dir == 0)
         return;
      double hc = ctx.Close(1, PERIOD_H1);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      double h200 = ctx.Buffer(m_h_e200, 0, 1);
      if(hc <= 0.0 || h50 == EMPTY_VALUE || h200 == EMPTY_VALUE)
         return;
      bool up = hc > h50;
      bool dn = hc < h50;
      if(m_trend == 1)
        {
         up = up && h50 > h200;
         dn = dn && h50 < h200;
        }
      if(dir > 0 && !up)
         return;
      if(dir < 0 && !dn)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr1;
      intent.tp_dist = 2.0 * atr1;
      intent.max_hold_min = 240;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_ema != INVALID_HANDLE)
         IndicatorRelease(m_h_ema);
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
      if(m_h_e200 != INVALID_HANDLE)
         IndicatorRelease(m_h_e200);
     }
  };
