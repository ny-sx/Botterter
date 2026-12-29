/* botterter-gold
NAME: gold_short_range_trap
TIMEFRAME: M15
FAMILY: gold_reversion
SHORT: yes
SEEN: yes
WHY_NOW: 11/25の安値3,427ドルと12/9の終値3,833ドルの間で、利上げを見た売りと安値での現物買いがぶつかっている。端を抜けても続かず戻る。方向が出ている普段のGOLDでは、この逆張りは負けてきた。
ENDS_WHEN: GOLDの日足が3,427ドルより下か、3,833ドルより上で引けたら終わり（もみ合いを抜けた）。
RATIONALE: >
  Two strong sides hold gold in a range: sellers who expect higher US rates and physical buyers at low prices. A break
  of the 5-day extreme then runs into the other side. When the low of the last 8 M15 bars is at least 0.1 x ATR(14) of
  H1 below the low of the 460 bars before them and an M15 bar closes back above that old low by as much, buy (the
  mirror for highs: sell). Stop behind the extreme, 8 hours at most, signals between 02:00 and 21:15 (server). Known
  before writing: fading failed breaks of the previous day and week lost since 2015 (wiki/fx_gold/backlog_done.md), as
  expected of a trending market. The bet is on the range, and ends with it.
PARAMS:
  pierce: {default: 0.1, grid: [0.1]}
  buffer: {default: 0.25, grid: [0.25]}
  rr: {default: 2.0, grid: [2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldShortRangeTrap : public CGoldSignal
  {
private:
   double            m_pierce;
   double            m_buffer;
   double            m_rr;

   int               Hm(const datetime t)
     {
      MqlDateTime d;
      TimeToStruct(t, d);
      return d.hour * 100 + d.min;
     }

public:
                     CGoldShortRangeTrap(void)
     {
      m_pierce = 0.1;
      m_buffer = 0.25;
      m_rr = 2.0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "pierce")
        {
         m_pierce = value;
         return true;
        }
      if(key == "buffer")
        {
         m_buffer = value;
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
      return true;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      // the last bar before a break is reported closed only when the market opens again: no entry then
      if(ctx.server_time - ctx.bar_time > 1500)
         return;
      int hm = Hm(ctx.bar_time);
      if(hm < 145 || hm > 2100)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0 || ctx.Bars() < 480)
         return;
      double old_lo = ctx.Lowest(460, 9);
      double old_hi = ctx.Highest(460, 9);
      double lo = ctx.Lowest(8, 1);
      double hi = ctx.Highest(8, 1);
      double c1 = ctx.Close(1);
      double c2 = ctx.Close(2);
      double d = m_pierce * atr;
      double stop = 0.0;
      if(lo <= old_lo - d && c1 >= old_lo + d && c2 < old_lo + d)
        {
         intent.action = BG_BUY;
         stop = c1 - lo;
        }
      else
         if(hi >= old_hi + d && c1 <= old_hi - d && c2 > old_hi - d)
           {
            intent.action = BG_SELL;
            stop = hi - c1;
           }
         else
            return;
      intent.sl_dist = stop + m_buffer * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 480;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
