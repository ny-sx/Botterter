/* botterter-gold
NAME: gold_short_lunar_dip
TIMEFRAME: M15
FAMILY: gold_session
SHORT: yes
SEEN: yes
WHY_NOW: 春節前の中国と、値下がりを喜ぶインドの現物買いが重なる時期（12/24に上海は6〜9ドル、インドは最大8ドルの上乗せ）。米国時間に売られた分を、翌朝の上海が拾う。春節が過ぎればこの買いは細る。
ENDS_WHEN: 中国の春節休み前の最後の取引日（2/4）が終わったら。その前でも、上海の上乗せがなくなり割引になったと報じられたら終わり。
ENDS_ON: 2027-02-05
RATIONALE: >
  Physical buyers in Shanghai and Mumbai buy what the US session sold, and do so most before the lunar new year. When
  gold fell by at least dip x ATR(14) of H1 from 15:00 (server) to the end of the last trading day, buy at 02:45, just
  before Shanghai opens in winter (03:00), and hold until 10:00, when its day session is over. Long only. Known before
  writing: the same dip bought at 02:15 with the daily trend was +0.074 R / 184 since 2024 and weak on the older years
  (wiki/fx_gold/backlog_done.md), so the effect is small in general; the bet is on the season. Weak points: buys in a
  falling market; in summer time Shanghai opens an hour later on this clock (part of the check).
PARAMS:
  dip: {default: 0.75, grid: [0.75]}
  atr_sl: {default: 1.5, grid: [1.5]}
  rr: {default: 2.0, grid: [2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldShortLunarDip : public CGoldSignal
  {
private:
   double            m_dip;
   double            m_atr_sl;
   double            m_rr;

   int               Hm(const datetime t)
     {
      MqlDateTime d;
      TimeToStruct(t, d);
      return d.hour * 100 + d.min;
     }

public:
                     CGoldShortLunarDip(void)
     {
      m_dip = 0.75;
      m_atr_sl = 1.5;
      m_rr = 2.0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "dip")
        {
         m_dip = value;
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
      return true;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      if(ctx.position != 0)
         return;
      // the last bar before a break is reported closed only when the market opens again: no entry then
      if(ctx.server_time - ctx.bar_time > 1500)
         return;
      if(Hm(ctx.bar_time) != 230)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      if(atr <= 0.0)
         return;
      // the last trading day: its close, and its price at 15:00
      long today = (long)ctx.bar_time / 86400;
      long last = 0;
      double end = 0.0;
      double start = 0.0;
      for(int j = 1; j <= 120; j++)
        {
         datetime t = ctx.Time(j);
         if(t <= 0)
            return;
         long day = (long)t / 86400;
         if(day == today)
            continue;
         if(last == 0)
           {
            last = day;
            end = ctx.Close(j);
           }
         if(day != last)
            return;
         if(Hm(t) < 1500)
           {
            start = ctx.Close(j);
            break;
           }
        }
      if(start <= 0.0 || end <= 0.0 || start - end < m_dip * atr)
         return;
      intent.action = BG_BUY;
      intent.sl_dist = m_atr_sl * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 435;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
