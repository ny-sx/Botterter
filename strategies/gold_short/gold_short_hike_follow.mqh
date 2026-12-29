/* botterter-gold
NAME: gold_short_hike_follow
TIMEFRAME: M15
FAMILY: gold_session
SHORT: yes
SEEN: yes
WHY_NOW: 1月の追加利上げは約85%、3月はさらに約63%と見られ、まだ決まっていない。米国の朝の材料で利上げの見方が動くと、その日の引けまで同じ向きの売買が続きやすい。金利の先行きが固まっている時期には効かない。
ENDS_WHEN: CME FedWatchで、3月の会合までの追加利上げの確率が20%未満か90%超になったら終わり（見方が固まり、動く余地がなくなる）。
RATIONALE: >
  While the path of the Fed is open, US morning news changes the expected rate and large holders adjust over the whole
  day. When gold moved by at least move x ATR(14) of H1 from 15:15 to 17:30 (server; 08:15 to 10:30 in New York, after
  the usual releases), go with it until 22:45. Both directions. Known before writing: following the first move after
  US releases, and the New York move at the COMEX close, lost over 2024-2026 (wiki/fx_gold/backlog_done.md). The bet
  is that an open rate path makes the difference; it may well fail.
PARAMS:
  move: {default: 1.5, grid: [1.5]}
  atr_sl: {default: 1.5, grid: [1.5]}
  rr: {default: 2.0, grid: [2.0]}
*/
#include <Botterter/Gold/Framework.mqh>

class CGoldShortHikeFollow : public CGoldSignal
  {
private:
   double            m_move;
   double            m_atr_sl;
   double            m_rr;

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

public:
                     CGoldShortHikeFollow(void)
     {
      m_move = 1.5;
      m_atr_sl = 1.5;
      m_rr = 2.0;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "move")
        {
         m_move = value;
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
      if(Hm(ctx.bar_time) != 1715)
         return;
      double atr = ctx.Atr(14, 1, PERIOD_H1);
      double start = CloseAt(ctx, 1500);
      if(atr <= 0.0 || start <= 0.0)
         return;
      double d = ctx.Close(1) - start;
      if(MathAbs(d) < m_move * atr)
         return;
      intent.action = (d > 0.0) ? BG_BUY : BG_SELL;
      intent.sl_dist = m_atr_sl * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 315;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
     }
  };
