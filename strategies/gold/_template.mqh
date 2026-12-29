/* botterter-gold
NAME: gold_template
TIMEFRAME: M5
FAMILY: gold_trend
RATIONALE: >
  Template and plumbing check only (no claimed edge): an EMA crossover on closed M5 bars with an ATR stop and a fixed
  reward / risk. A real module states the classic method it builds on, what it adds (higher-timeframe filter,
  session, confirmation, conviction) and why GOLD in particular (sessions, fixes, round numbers, releases, spreads).
PARAMS:
  fast: {default: 20, grid: [20]}
  slow: {default: 50, grid: [50, 100]}
  atr_sl: {default: 1.5, grid: [1.5]}
  rr: {default: 1.5, grid: [1.5]}
*/
// HOW TO WRITE A MODULE (copy this file to strategies/gold/gold_<idea>.mqh)
// - The header above is YAML inside the first comment: NAME = the file name without .mqh; TIMEFRAME = M1 | M5 | M15;
//   FAMILY = gold_breakout | gold_reversion | gold_session | gold_trend | gold_pattern | gold_other; RATIONALE;
//   PARAMS = every parameter with its default and its grid (all grid combinations together: at most 8).
// - Optional OVERNIGHT: yes (human decision 2026-12-23): the framework keeps this module's position over the weekday
//   daily break (KIWAMI GOLD# has no swap) up to overnight_max_hold_min; flat on Friday evening, at the weekend
//   and on the days in early_closes. Without it (the default) every position is closed before the daily break.
// - Optional SEEN: yes (human decision 2026-12-29): the idea, or a change to it, came from looking at trades of the demo
//   or at gold's market of the newest 90 days (a human's comment, the weekly demo review, the AI trader's records). The
//   gate is the same, but only the module's own trades on the demo count for a live candidacy. In doubt: yes.
// - Exactly one class, named C + the NAME in CamelCase (gold_asia_breakout -> CGoldAsiaBreakout), derived from
//   CGoldSignal. Nothing else at the top level (no global variables, functions, #define or other #include).
// - SetParam(key, value) sets every PARAMS key (called before Init). Init creates indicator handles. OnBar runs once
//   per closed bar of TIMEFRAME: read closed bars through ctx (shift >= 1) and fill `intent`: BG_BUY / BG_SELL with
//   sl_dist and tp_dist (price distances, required), optional max_hold_min, conviction 0..1 and trail_dist; or
//   BG_CLOSE. OnTickManage (optional) may close the open position between bars.
// - Break-even exit (human decision 2026-12-24): compare every idea with and without it; how to write it (OnTickManage,
//   parameter be with the grid [0, 75]) is in strategies/gold/gold_level_break_vol_be.mqh.
// - The framework sizes, sends and closes every order, applies the spread guard, the release windows, the daily
//   break, the loss limits and the kill switch. Modules never call order, position, account, file, chart, network,
//   timer or random functions (botterter fx gold lint lists what it refuses).
#include <Botterter/Gold/Framework.mqh>

class CGoldTemplate : public CGoldSignal
  {
private:
   int               m_fast;
   int               m_slow;
   double            m_atr_sl;
   double            m_rr;
   int               m_h_fast;
   int               m_h_slow;

public:
                     CGoldTemplate(void)
     {
      m_fast = 20;
      m_slow = 50;
      m_atr_sl = 1.5;
      m_rr = 1.5;
      m_h_fast = INVALID_HANDLE;
      m_h_slow = INVALID_HANDLE;
     }

   virtual bool      SetParam(const string key, const double value)
     {
      if(key == "fast")
        {
         m_fast = (int)value;
         return true;
        }
      if(key == "slow")
        {
         m_slow = (int)value;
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
      m_h_fast = iMA(ctx.Symbol(), ctx.Timeframe(), m_fast, 0, MODE_EMA, PRICE_CLOSE);
      m_h_slow = iMA(ctx.Symbol(), ctx.Timeframe(), m_slow, 0, MODE_EMA, PRICE_CLOSE);
      return m_h_fast != INVALID_HANDLE && m_h_slow != INVALID_HANDLE;
     }

   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent)
     {
      double f1 = ctx.Buffer(m_h_fast, 0, 1);
      double f2 = ctx.Buffer(m_h_fast, 0, 2);
      double s1 = ctx.Buffer(m_h_slow, 0, 1);
      double s2 = ctx.Buffer(m_h_slow, 0, 2);
      if(f1 == EMPTY_VALUE || f2 == EMPTY_VALUE || s1 == EMPTY_VALUE || s2 == EMPTY_VALUE)
         return;
      double atr = ctx.Atr(14);
      if(atr <= 0.0)
         return;
      if(f2 <= s2 && f1 > s1)
         intent.action = BG_BUY;
      else
         if(f2 >= s2 && f1 < s1)
            intent.action = BG_SELL;
         else
            return;
      intent.sl_dist = m_atr_sl * atr;
      intent.tp_dist = m_rr * intent.sl_dist;
      intent.max_hold_min = 240;
      intent.conviction = 1.0;
     }

   virtual void      Deinit(void)
     {
      if(m_h_fast != INVALID_HANDLE)
         IndicatorRelease(m_h_fast);
      if(m_h_slow != INVALID_HANDLE)
         IndicatorRelease(m_h_slow);
     }
  };
