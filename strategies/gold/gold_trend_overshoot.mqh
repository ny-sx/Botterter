/* botterter-gold
NAME: gold_trend_overshoot
TIMEFRAME: M15
FAMILY: gold_reversion
RATIONALE: >
  Fading an overshoot (the human's own manual method, comment #2 on 2026-12-20: "counter-trade overshoots and take
  profit early"), but only in the direction of the hour chart: buy a sharp M15 drop while H1 is above its EMA(50),
  sell a sharp M15 spike while H1 is below it. Classic method: Bollinger / Keltner-style mean reversion, with the
  higher-timeframe filter of "buy the dip in an uptrend". Why GOLD: gold trends for hours (a plain fade of M5 / M15
  overshoots lost money in every half year of 2024 .. 2026, even before costs), but sharp moves against the hourly
  trend are often stop runs and liquidations that snap back. Exploration on XM's GOLD# M1 bars (2024-01 .. 2026-07,
  next M1 open entry, bar spread + 0.05, US release windows excluded): 575 trades, +29 R, PF 1.09 (k 2, rr 1.5, H1
  EMA50 filter); the plain fade with the same trigger: -0.1 R per trade. Overshoot = the first closed M15 bar whose
  close is more than k ATR(14) beyond EMA(20). Stop 1 ATR, target rr ATR, at most 120 minutes. Server hours 02 .. 21
  (bar open), weekdays. trend = 1 also requires H1 EMA(50) above (below) EMA(200).
PARAMS:
  k: {default: 2.0, grid: [2.0]}
  rr: {default: 1.5, grid: [1.0, 1.5]}
  trend: {default: 0, grid: [0, 1]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldTrendOvershoot : public CGoldSignal
  {
private:
   double            m_k;
   double            m_rr;
   int               m_trend;
   int               m_h_ema;
   int               m_h_e50;
   int               m_h_e200;

public:
                     CGoldTrendOvershoot(void)
     {
      m_k = 2.0;
      m_rr = 1.5;
      m_trend = 0;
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
      if(key == "rr")
        {
         m_rr = value;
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
      if(z1 < -m_k && z2 >= -m_k)
         dir = 1;
      else
         if(z1 > m_k && z2 <= m_k)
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
      intent.sl_dist = atr1;
      intent.tp_dist = m_rr * atr1;
      intent.max_hold_min = 120;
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
