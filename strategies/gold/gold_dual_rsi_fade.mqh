/* botterter-gold
NAME: gold_dual_rsi_fade
TIMEFRAME: M5
FAMILY: gold_reversion
RATIONALE: >
  The human's own method as written in comments #2 and #3 (2026-12-20 / 21): "overshoot counter-trades with an early
  profit"; "on 1m and 5m I watch RSI and the deviation from the moving average for the overshoot; very sudden moves, or
  spots where a breakout is technically likely, I skip". Mechanised: on a closed M5 bar, RSI(14) below lo (above
  100 - lo) and the close more than 2 ATR(14, simple mean) beyond EMA(20), and the last closed M1 bar the same (RSI(14)
  and 2 ATR from its EMA(20)): both timeframes agree. Only in the direction of the hour chart (H1 close vs EMA(50); the
  plain fade lost in every half year). Skips: a too sudden move = the signal bar's range above 4 M5 ATR; breakout
  likely = the bar went through the previous day's low (for a buy) or high (for a sell). Stop 1.5 ATR, target 1 ATR
  (early profit), at most 60 minutes, server hours 02 .. 21. Python exploration on XM's GOLD# M1 bars (2024-01 ..
  2026-07): lo 25: 228 trades +17.5 R PF 1.22 with the prior-day skip (0.35 a day); lo 30: 895 trades -44 R. This is
  a check of the human's rule on real ticks, not a gate candidate: about 0.35 trades a day is below the gate's
  200-trade floor.
PARAMS:
  lo: {default: 25, grid: [25]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldDualRsiFade : public CGoldSignal
  {
private:
   double            m_lo;
   int               m_h_ema;
   int               m_h_rsi;
   int               m_h_ema1;
   int               m_h_rsi1;
   int               m_h_e50;

public:
                     CGoldDualRsiFade(void)
     {
      m_lo = 25.0;
      m_h_ema = INVALID_HANDLE;
      m_h_rsi = INVALID_HANDLE;
      m_h_ema1 = INVALID_HANDLE;
      m_h_rsi1 = INVALID_HANDLE;
      m_h_e50 = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "lo")
        {
         m_lo = value;
         return true;
        }
      return false;
     }

   virtual bool      Init(CGoldContext &ctx)
     {
      m_h_ema = iMA(ctx.Symbol(), ctx.Timeframe(), 20, 0, MODE_EMA, PRICE_CLOSE);
      m_h_rsi = iRSI(ctx.Symbol(), ctx.Timeframe(), 14, PRICE_CLOSE);
      m_h_ema1 = iMA(ctx.Symbol(), PERIOD_M1, 20, 0, MODE_EMA, PRICE_CLOSE);
      m_h_rsi1 = iRSI(ctx.Symbol(), PERIOD_M1, 14, PRICE_CLOSE);
      m_h_e50 = iMA(ctx.Symbol(), PERIOD_H1, 50, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_ema != INVALID_HANDLE && m_h_rsi != INVALID_HANDLE && m_h_ema1 != INVALID_HANDLE &&
             m_h_rsi1 != INVALID_HANDLE && m_h_e50 != INVALID_HANDLE;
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
      double atr1 = ctx.Atr(14, 1, PERIOD_M1);
      double e = ctx.Buffer(m_h_ema, 0, 1);
      double r = ctx.Buffer(m_h_rsi, 0, 1);
      double e1 = ctx.Buffer(m_h_ema1, 0, 1);
      double r1 = ctx.Buffer(m_h_rsi1, 0, 1);
      double h50 = ctx.Buffer(m_h_e50, 0, 1);
      double hc = ctx.Close(1, PERIOD_H1);
      if(atr <= 0.0 || atr1 <= 0.0 || e == EMPTY_VALUE || r == EMPTY_VALUE || e1 == EMPTY_VALUE ||
         r1 == EMPTY_VALUE || h50 == EMPTY_VALUE || hc <= 0.0)
         return;
      double c = ctx.Close(1);
      double c1 = ctx.Close(1, PERIOD_M1);
      double z = (c - e) / atr;
      double z1 = (c1 - e1) / atr1;
      int dir = 0;
      if(z < -2.0 && r < m_lo && z1 < -2.0 && r1 < m_lo && hc > h50)
         dir = 1;
      else
         if(z > 2.0 && r > 100.0 - m_lo && z1 > 2.0 && r1 > 100.0 - m_lo && hc < h50)
            dir = -1;
      if(dir == 0)
         return;
      if(ctx.High(1) - ctx.Low(1) > 4.0 * atr)
         return;
      double pdh = ctx.High(1, PERIOD_D1);
      double pdl = ctx.Low(1, PERIOD_D1);
      if(pdh <= 0.0 || pdl <= 0.0)
         return;
      if(dir > 0 && ctx.Low(1) <= pdl)
         return;
      if(dir < 0 && ctx.High(1) >= pdh)
         return;
      intent.action = (dir > 0) ? BG_BUY : BG_SELL;
      intent.sl_dist = 1.5 * atr;
      intent.tp_dist = 1.0 * atr;
      intent.max_hold_min = 60;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_ema != INVALID_HANDLE)
         IndicatorRelease(m_h_ema);
      if(m_h_rsi != INVALID_HANDLE)
         IndicatorRelease(m_h_rsi);
      if(m_h_ema1 != INVALID_HANDLE)
         IndicatorRelease(m_h_ema1);
      if(m_h_rsi1 != INVALID_HANDLE)
         IndicatorRelease(m_h_rsi1);
      if(m_h_e50 != INVALID_HANDLE)
         IndicatorRelease(m_h_e50);
     }
  };
