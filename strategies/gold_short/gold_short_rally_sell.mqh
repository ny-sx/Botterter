/* botterter-gold
NAME: gold_short_rally_sell
TIMEFRAME: M15
FAMILY: gold_session
SHORT: yes
SEEN: yes
WHY_NOW: ドル指数が21か月ぶりの高さ、米10年金利が5%前後で、GOLDは年初から約17%安い。アジアと欧州で上がった分を、米国勢が戻り売りする。ドル高と金利高が続く間だけの形で、上げ相場では逆に踏まれる。
ENDS_WHEN: GOLDの日足が50日平均（EMA）を上回って引けるか、ドル指数の日足が50日平均を下回って引けたら終わり。
RATIONALE: >
  Selling the rally in a bear market driven by US yields and the dollar: Asia and Europe lift the price, the US sells
  it. Only while the last D1 close is below its EMA50. When the price at 15:15 (server) is at least lift x ATR(14) of
  H1 above the open of the day, the first M15 close between 15:45 and 19:00 below the low of the 8 bars before it is
  sold and held until 22:45. Short only: the break of the 2-hour low shows that the sellers are there. Nothing on this
  exact form stands in the records. Weak point: short only, it lives from the falling market.
PARAMS:
  lift: {default: 0.75, grid: [0.75]}
  atr_sl: {default: 1.5, grid: [1.5]}
  rr: {default: 2.0, grid: [2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldShortRallySell : public CGoldSignal
  {
private:
   double            m_lift;
   double            m_atr_sl;
   double            m_rr;
   int               m_h_ema;

   int               Hm(const datetime t)
     {
      MqlDateTime d;
      TimeToStruct(t, d);
      return d.hour * 100 + d.min;
     }

   // Close of today's bar that opened at `hm` (server clock), 0 when it is missing
   double            CloseAt(CGoldContext &ctx, const int hm)
     {
      long today = (long)ctx.bar_time / 86400;
      for(int j = 1; j <= 100; j++)
        {
         datetime t = ctx.Time(j);
         if(t <= 0 || (long)t / 86400 != today)
            break;
         if(Hm(t) == hm)
            return ctx.Close(j);
        }
      return 0.0;
     }

   double            DayOpen(CGoldContext &ctx)
     {
      long today = (long)ctx.bar_time / 86400;
      double open = 0.0;
      for(int j = 1; j <= 100; j++)
        {
         datetime t = ctx.Time(j);
         if(t <= 0 || (long)t / 86400 != today)
            break;
         open = ctx.Open(j);
        }
      return open;
     }

public:
                     CGoldShortRallySell(void)
     {
      m_lift = 0.75;
      m_atr_sl = 1.5;
      m_rr = 2.0;
      m_h_ema = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "lift")
        {
         m_lift = value;
         return true;
        }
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
      m_h_ema = iMA(ctx.Symbol(), PERIOD_D1, 50, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_ema != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      // the last bar before a break is reported closed only when the market opens again: no entry then
      if(ctx.server_time - ctx.bar_time > 1500)
         return;
      int hm = Hm(ctx.bar_time);
      if(hm < 1530 || hm > 1845)
         return;
      double ema = ctx.Buffer(m_h_ema, 0, 1);
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(ema == EMPTY_VALUE || atr <= 0.0 || ctx.Close(1, PERIOD_D1) >= ema)
         return;
      double at = CloseAt(ctx, 1500);
      double open = DayOpen(ctx);
      if(at <= 0.0 || open <= 0.0 || at - open < m_lift * atr)
         return;
      if(ctx.Close(1) >= ctx.Lowest(8, 2))
         return;
      // only the first such close of the day
      for(int j = 2; j <= 15 && Hm(ctx.Time(j)) >= 1530; j++)
         if(ctx.Close(j) < ctx.Lowest(8, j + 1))
            return;
      intent.action = BG_SELL;
      intent.sl_dist = m_atr_sl * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 1365 - (hm / 100 * 60 + hm % 100 + 15);   // until 22:45
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_ema != INVALID_HANDLE)
         IndicatorRelease(m_h_ema);
     }
  };
