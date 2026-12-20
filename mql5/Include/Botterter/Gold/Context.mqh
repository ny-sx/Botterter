//+------------------------------------------------------------------+
//| Context.mqh  (botterter GOLD EA lane, human-owned)               |
//| wiki/markets/gold_ea.md                                          |
//|                                                                  |
//| What a signal module sees (CGoldContext) and what it may ask for |
//| (GoldIntent). The context hands out CLOSED bars only (shift >= 1)|
//| so a decision made at a bar close is the same in the strategy    |
//| tester and live. A shift below 1 is clamped to 1 and counted as  |
//| a violation (the gate fails a run with violations).              |
//+------------------------------------------------------------------+
#ifndef BOTTERTER_GOLD_CONTEXT_MQH
#define BOTTERTER_GOLD_CONTEXT_MQH

enum ENUM_BG_ACTION
  {
   BG_NONE  = 0,   // do nothing
   BG_BUY   = 1,   // open a long position (closes an open short first)
   BG_SELL  = 2,   // open a short position (closes an open long first)
   BG_CLOSE = 3    // close this module's position
  };

// What a module asks for. Distances are in PRICE (USD per ounce for GOLD), measured from the entry.
struct GoldIntent
  {
   ENUM_BG_ACTION    action;
   double            sl_dist;        // stop-loss distance, required (> 0)
   double            tp_dist;        // take-profit distance, required (> 0)
   int               max_hold_min;   // close after this many minutes (0 = the framework's maximum)
   double            conviction;     // 0 .. 1: share of the full risk per trade (1 = full)
   double            trail_dist;     // > 0: the stop trails this far behind the best price
   void              Reset(void)
     {
      action = BG_NONE;
      sl_dist = 0.0;
      tp_dist = 0.0;
      max_hold_min = 0;
      conviction = 1.0;
      trail_dist = 0.0;
     }
  };

class CGoldContext
  {
private:
   string            m_symbol;
   ENUM_TIMEFRAMES   m_tf;
   int               m_violations;

   ENUM_TIMEFRAMES   Tf(ENUM_TIMEFRAMES tf)
     {
      if(tf == PERIOD_CURRENT)
         return m_tf;
      return tf;
     }
   int               Shift(int shift)
     {
      if(shift < 1)
        {
         m_violations++;
         return 1;
        }
      return shift;
     }

public:
   // filled by the framework before every call
   datetime          bar_time;        // open time of the newest CLOSED bar of the module's timeframe
   datetime          server_time;     // trade server clock now (time of the last tick)
   double            bid;
   double            ask;
   double            spread;          // ask - bid now, in price
   double            spread_median;   // recent median spread, in price
   double            point;
   double            tick_size;
   int               digits;
   int               position;        // this module's open position: +1 long, -1 short, 0 flat
   double            position_price;  // its entry price
   datetime          position_time;   // its entry time
   double            position_sl;
   double            position_tp;

                     CGoldContext(void)
     {
      m_symbol = "";
      m_tf = PERIOD_M5;
      m_violations = 0;
      bar_time = 0;
      server_time = 0;
      bid = 0.0;
      ask = 0.0;
      spread = 0.0;
      spread_median = 0.0;
      point = 0.0;
      tick_size = 0.0;
      digits = 0;
      position = 0;
      position_price = 0.0;
      position_time = 0;
      position_sl = 0.0;
      position_tp = 0.0;
     }

   void              Setup(string symbol, ENUM_TIMEFRAMES tf)
     {
      m_symbol = symbol;
      m_tf = tf;
     }
   string            Symbol(void)     { return m_symbol; }
   ENUM_TIMEFRAMES   Timeframe(void)  { return m_tf; }
   int               Violations(void) { return m_violations; }
   double            Mid(void)        { return (bid + ask) / 2.0; }

   // ---- closed bars (shift 1 = the bar that just closed); tf PERIOD_CURRENT = the module's timeframe
   double            Open(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)  { return iOpen(m_symbol, Tf(tf), Shift(shift)); }
   double            High(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)  { return iHigh(m_symbol, Tf(tf), Shift(shift)); }
   double            Low(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)   { return iLow(m_symbol, Tf(tf), Shift(shift)); }
   double            Close(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT) { return iClose(m_symbol, Tf(tf), Shift(shift)); }
   long              Volume(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT) { return iVolume(m_symbol, Tf(tf), Shift(shift)); }
   datetime          Time(int shift, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)  { return iTime(m_symbol, Tf(tf), Shift(shift)); }
   int               Bars(ENUM_TIMEFRAMES tf = PERIOD_CURRENT)             { return iBars(m_symbol, Tf(tf)); }

   // An indicator value on a closed bar (handle from iMA, iATR, iRSI, ... created in Init); EMPTY_VALUE if missing
   double            Buffer(int handle, int buffer, int shift)
     {
      double v[1];
      if(handle == INVALID_HANDLE)
         return EMPTY_VALUE;
      if(CopyBuffer(handle, buffer, Shift(shift), 1, v) != 1)
         return EMPTY_VALUE;
      return v[0];
     }

   // Average true range of the `period` closed bars ending at `shift`, in price (0 when there are too few bars)
   double            Atr(int period, int shift = 1, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)
     {
      ENUM_TIMEFRAMES t = Tf(tf);
      int s0 = Shift(shift);
      if(period < 1 || iBars(m_symbol, t) < s0 + period + 1)
         return 0.0;
      double sum = 0.0;
      for(int i = s0; i < s0 + period; i++)
        {
         double h = iHigh(m_symbol, t, i);
         double l = iLow(m_symbol, t, i);
         double pc = iClose(m_symbol, t, i + 1);
         sum += MathMax(h, pc) - MathMin(l, pc);
        }
      return sum / period;
     }

   // Highest high / lowest low of `count` closed bars starting at `shift`
   double            Highest(int count, int shift = 1, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)
     {
      ENUM_TIMEFRAMES t = Tf(tf);
      int s0 = Shift(shift);
      double out = -DBL_MAX;
      for(int i = s0; i < s0 + count; i++)
         out = MathMax(out, iHigh(m_symbol, t, i));
      return out;
     }
   double            Lowest(int count, int shift = 1, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)
     {
      ENUM_TIMEFRAMES t = Tf(tf);
      int s0 = Shift(shift);
      double out = DBL_MAX;
      for(int i = s0; i < s0 + count; i++)
         out = MathMin(out, iLow(m_symbol, t, i));
      return out;
     }

   // High and low of today's closed bars whose open time is in [from_hm, to_hm) on the server clock (hhmm, e.g.
   // 100 .. 800 = the Asian session on XM's clock). False when no bar of today is in the window yet.
   bool              DayRange(int from_hm, int to_hm, double &hi, double &lo, ENUM_TIMEFRAMES tf = PERIOD_CURRENT)
     {
      ENUM_TIMEFRAMES t = Tf(tf);
      MqlDateTime now;
      TimeToStruct(server_time, now);
      long today = (long)server_time / 86400;
      hi = -DBL_MAX;
      lo = DBL_MAX;
      bool found = false;
      int n = iBars(m_symbol, t);
      for(int i = 1; i < n && i < 3000; i++)
        {
         datetime bt = iTime(m_symbol, t, i);
         if((long)bt / 86400 != today)
            break;
         MqlDateTime d;
         TimeToStruct(bt, d);
         int hm = d.hour * 100 + d.min;
         if(hm >= from_hm && hm < to_hm)
           {
            hi = MathMax(hi, iHigh(m_symbol, t, i));
            lo = MathMin(lo, iLow(m_symbol, t, i));
            found = true;
           }
        }
      return found;
     }

   // ---- the server clock
   int               ServerHour(void)   { MqlDateTime d; TimeToStruct(server_time, d); return d.hour; }
   int               ServerMinute(void) { MqlDateTime d; TimeToStruct(server_time, d); return d.min; }
   int               DayOfWeek(void)    { MqlDateTime d; TimeToStruct(server_time, d); return d.day_of_week; }
   int               ServerHM(void)     { MqlDateTime d; TimeToStruct(server_time, d); return d.hour * 100 + d.min; }
   // true while the server clock is in [start_hm, end_hm) (hhmm; wraps past midnight when start > end)
   bool              InWindow(int start_hm, int end_hm)
     {
      int hm = ServerHM();
      if(start_hm <= end_hm)
         return hm >= start_hm && hm < end_hm;
      return hm >= start_hm || hm < end_hm;
     }

   // The multiple of `step` (e.g. 10.0 = $10 round numbers) nearest to the mid price
   double            NearestRound(double step)
     {
      if(step <= 0.0)
         return Mid();
      return MathRound(Mid() / step) * step;
     }
  };

#endif
