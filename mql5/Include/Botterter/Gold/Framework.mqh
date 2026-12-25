//+------------------------------------------------------------------+
//| Framework.mqh  (botterter GOLD EA lane, human-owned)             |
//| wiki/markets/gold_ea.md                                          |
//|                                                                  |
//| The framework every GOLD expert advisor runs on. Agent-written   |
//| signal modules (strategies/gold/gold_<idea>.mqh) derive from     |
//| CGoldSignal and only say what they want (GoldIntent); everything |
//| that touches money is here:                                      |
//|  - lots from the risk per trade x conviction (Risk.mqh)          |
//|  - market orders with server-side SL / TP, magic 78000 + id,     |
//|    comment bg:<name>                                             |
//|  - the spread guard, the release windows (News.mqh), flat before |
//|    the daily break and on Friday evenings, the holding time      |
//|  - loss limits: module per day, account per day, account stop    |
//|  - the kill switch: Common\Files\botterter_gold_kill -> close    |
//|    everything and trade nothing while the file exists            |
//|  - (2026-12-22) live builds only: botterter_gold_kill_live and   |
//|    botterter_gold\halt_<login>.txt do the same (the live account |
//|    only); the host writes the halt file itself when the account  |
//|    loses BG_LIVE_WEEK_LOSS_PCT in a server week, _MONTH_ in a    |
//|    month, BG_LIVE_PEAK_DD_PCT from its balance peak or falls     |
//|    below BG_LIVE_ACCOUNT_STOP_PCT of its start; only a human     |
//|    removes it (Discord 再開 / `botterter fx gold resume`). A live  |
//|    host closes positions with a GOLD-lane magic that none of its |
//|    modules owns (a module removed from the build).               |
//|  - (2026-12-22) on a chart: the day's loss is rebuilt from the   |
//|    deal history after a reload, and botterter_gold\status_<login>|
//|    .txt is written every 30 s (the ops service reads it)         |
//|  - (2026-12-23) charts: the open trade's plan (holding time, trail,|
//|    risk, signal) is kept in botterter_gold\pos_<login>_<magic>    |
//|    .txt, so a reload keeps it and a trade closed meanwhile is     |
//|    logged; a close that failed is tried again every BG_RETRY_S    |
//|  - (2026-12-24) "market closed" (10018): no order or stop change |
//|    is sent for BG_CLOSED_WAIT_S (tester logs held 5,768 refused  |
//|    trailing-stop changes in one run, one a tick over the break); |
//|    a failed trailing-stop change waits BG_RETRY_S                |
//|  - (2026-12-24) the forward demo host (BOTTERTER_GOLD_FORWARD):  |
//|    a smaller risk per trade and its own daily limit per module   |
//|    (forward_* in the yaml), no open-risk cap and no daily limit  |
//|    of the account: no module misses an entry because of another  |
//|  - (2026-12-24) charts: entries are sent without waiting for the |
//|    answers (OrderSendAsync, answered in Transaction), the modules|
//|    without a position go first; both hosts close positions of    |
//|    modules that are no longer in the build                       |
//|  - (2026-12-24) live builds: an entry whose risk per trade is    |
//|    less than the minimum lot goes in with the minimum lot, also  |
//|    in the trial, and counts in the open-risk cap as the risk per |
//|    trade it was meant to have (CapRisk)                          |
//|  - (2026-12-24) live builds: what a human operates from Discord  |
//|    besides the kill switch (Control.mqh: no new trades, windows  |
//|    without positions, a module taken out at once); the status    |
//|    file names the open positions and is written at every change  |
//|  - (2026-12-25) both hosts ask for the loss at a stop when they  |
//|    start and on every timer, so the terminal has the exchange    |
//|    rate before a signal needs it (Risk.mqh, CanPrice); an entry  |
//|    without that price is skipped as no_price, not as lots        |
//|  - (2026-12-25) live builds: the week's and the month's result   |
//|    and the calendar in the status file are right while the host  |
//|    is stopped too, the results also before the first tick after a|
//|    start (a closed market)                                       |
//|  - (2026-12-25) a position closed by hand (phone, web: its deal  |
//|    has the magic 0) counts in its module's day and in its trial; |
//|    live builds: the last close of a trial is judged as well      |
//|  - REAL ACCOUNTS ARE REFUSED unless the build defines            |
//|    BOTTERTER_GOLD_LIVE (only the live host's build does,         |
//|    fx/gold/live.py, for human-approved modules)                  |
//|  - (2026-12-24) a rehearsal (BOTTERTER_GOLD_REHEARSE too) is the |
//|    live build for a demo account: on a real one, or on the one   |
//|    the forward host trades, it stays on its chart and does       |
//|    nothing                                                       |
//|  - one CSV row per closed trade (Common\Files\botterter_gold\);  |
//|    in the strategy tester also the ticks per server day and a    |
//|    summary (OnTester)                                            |
//| Values: GoldRiskLimits.mqh, generated from the human-only        |
//| config/fx_gold_risk_limits.yaml.                                 |
//+------------------------------------------------------------------+
#ifndef BOTTERTER_GOLD_FRAMEWORK_MQH
#define BOTTERTER_GOLD_FRAMEWORK_MQH

#ifdef BOTTERTER_GOLD_LIVE
#undef BOTTERTER_GOLD_FORWARD          // the real account never runs on the forward demo's limits
#define BG_HOST
#ifndef BOTTERTER_GOLD_REHEARSE
#define BG_REAL_MONEY
#endif
#endif
#ifdef BOTTERTER_GOLD_FORWARD
#define BG_HOST
#endif

#include <Botterter/Gold/GoldRiskLimits.mqh>
#include <Botterter/Gold/Context.mqh>
#include <Botterter/Gold/News.mqh>
#include <Botterter/Gold/Risk.mqh>
#ifdef BOTTERTER_GOLD_LIVE
#include <Botterter/Gold/Control.mqh>
#endif

#define BG_FRAMEWORK_VERSION "1"
#define BG_MAGIC_BASE 78000
#define BG_DIR "botterter_gold"
#define BG_KILL_FILE "botterter_gold_kill"
#define BG_DEVIATION 30
#define BG_KILL_FILE_LIVE "botterter_gold_kill_live"
#define BG_STATUS_S 30
#define BG_GUARD_S 30
#define BG_RETRY_S 5
#define BG_CLOSED_WAIT_S 60
#define BG_HISTORY_WAIT_S 3600
#ifdef BOTTERTER_GOLD_LIVE
#define BG_STOP_PCT BG_LIVE_ACCOUNT_STOP_PCT
#define BG_KIND "live"
#else
#define BG_STOP_PCT BG_ACCOUNT_STOP_PCT
#define BG_KIND "forward"
#endif

//--- the base class of every signal module
class CGoldSignal
  {
public:
                     CGoldSignal(void) {}
   virtual          ~CGoldSignal(void) {}
   // create indicator handles here (iMA, iATR, ... on ctx.Symbol() / ctx.Timeframe()); false = the EA does not start
   virtual bool      Init(CGoldContext &ctx) { return true; }
   // one parameter (every PARAMS key of the module's header); false = unknown key
   virtual bool      SetParam(const string key, const double value) { return false; }
   // once per closed bar of the module's TIMEFRAME
   virtual void      OnBar(CGoldContext &ctx, GoldIntent &intent) {}
   // optional, every tick while this module holds a position: set intent.action = BG_CLOSE to close it
   virtual void      OnTickManage(CGoldContext &ctx, GoldIntent &intent) {}
   virtual void      Deinit(void) {}
  };

//--- one module in an EA
class CGoldSlot
  {
public:
   CGoldSignal      *sig;
   string            name;
   string            version;
   ENUM_TIMEFRAMES   tf;
   long              magic;
   bool              overnight;       // header OVERNIGHT: yes (human decision 2026-12-23): kept over the daily break
   CGoldContext      ctx;
   datetime          last_bar;
   // the open trade
   ulong             pos_ticket;
   long              pos_id;
   bool              awaiting;        // an entry was sent, its position not seen yet
   datetime          awaiting_since;
   long              request_id;      // charts: the terminal's id (from 0) of that entry (SendAsync), -1 = answered
   bool              busy;            // this tick: it holds a position or awaits one (Tick: worked after the others)
   int               dir;
   GoldIntent        entry;
   datetime          signal_time;
   double            signal_bid;
   double            signal_ask;
   double            sl_dist;
   double            lots;
   double            risk_money;
   double            spread_cost;
   double            best_price;
   string            close_reason;
   datetime          close_failed;    // the last close order that failed (the next try after BG_RETRY_S)
   datetime          trail_failed;    // the last trailing-stop change that failed (the next try after BG_RETRY_S)
   datetime          final_since;     // charts: closed, its closing deal not in the history yet (GMT)
   // per server day
   long              day;
   double            day_pnl;
   bool              day_halted;
   // the live trial (live builds, human decision 2026-12-22): this magic's first BG_LIVE_TRIAL_TRADES closes on the
   // account, from the deal history (a reload recounts them)
   int               trial_closes;
   double            trial_net;       // closed net of the trial's trades (and the open one's entry costs)
   double            trial_end;       // the balance right after the trial's last close; 0 = not over, or not judged yet
   bool              trial_failed;

                     CGoldSlot(void)
     {
      sig = NULL;
      name = "";
      version = "";
      tf = PERIOD_M5;
      magic = 0;
      overnight = false;
      last_bar = 0;
      busy = false;
      day = 0;
      day_pnl = 0.0;
      day_halted = false;
      trial_closes = 0;
      trial_net = 0.0;
      trial_end = 0.0;
      trial_failed = false;
      ClearTrade();
     }
   void              ClearTrade(void)
     {
      pos_ticket = 0;
      pos_id = 0;
      awaiting = false;
      awaiting_since = 0;
      request_id = -1;
      dir = 0;
      entry.Reset();
      signal_time = 0;
      signal_bid = 0.0;
      signal_ask = 0.0;
      sl_dist = 0.0;
      lots = 0.0;
      risk_money = 0.0;
      spread_cost = 0.0;
      best_price = 0.0;
      close_reason = "";
      close_failed = 0;
      trail_failed = 0;
      final_since = 0;
     }
  };

//--- the framework
class CGoldFramework
  {
private:
   CGoldSlot        *m_slots[];
   CGoldRisk         m_risk;
   CGoldNews         m_news;
   string            m_symbol;
   string            m_run_id;
   string            m_build_hash;
   bool              m_tester;
   bool              m_async;         // entries do not wait for the server's answer (charts, 2026-12-24)
   bool              m_probe;
   bool              m_stopped;       // account stop: nothing more until a human restarts the EA
   bool              m_killed;
   datetime          m_kill_checked;
   double            m_fixed_lots;
   double            m_start_balance;
   long              m_day;
   double            m_day_equity;
   double            m_day_balance;
   bool              m_day_halted;
   int               m_log;
   int               m_trades;
   double            m_net;
   // the tester's tick count per server day
   long              m_days[];
   int               m_day_ticks[];
   datetime          m_first_tick;
   datetime          m_last_tick;
   bool              m_summary_done;
   // why entries were skipped
   int               m_skip_spread;
   int               m_skip_news;
   int               m_skip_clock;
   int               m_skip_loss;
   int               m_skip_risk;
   int               m_skip_manual;    // live: held by a human (Control.mqh)
   int               m_skip_lots;
   int               m_skip_invalid;
   int               m_send_failed;
   datetime          m_closed_until;  // "market closed": nothing is sent before this (server time)
   // live account guard and the status file (charts only, 2026-12-22)
   double            m_peak;          // the balance's high-water mark since the start or the last resume
   double            m_week_net;      // closed trades this server week (since a resume), account currency
   double            m_month_net;
   datetime          m_guard_checked;
   datetime          m_trial_checked;
   datetime          m_status_written;
   int               m_day_reloads;   // charts: LoadDay runs again on the first ticks (the history may still load)
   datetime          m_day_reload_at;
   datetime          m_resumed;
   string            m_halt;          // why the live host halted itself ("" = not halted by itself)
   string            m_status_key;    // live: what the last status file said of stops and positions (StatusKey)
   bool              m_taken;         // rehearsal: this is the forward demo's account
   bool              m_price_ok;      // hosts: the loss at a stop can be priced in the account's currency
#ifdef BOTTERTER_GOLD_LIVE
   CGoldControl      m_control;       // what a human operates from Discord (2026-12-24)
#endif

   string            T(datetime t) { return TimeToString(t, TIME_DATE | TIME_SECONDS); }
   string            D(double v, int digits) { return DoubleToString(v, digits); }

   void              Log(string line)
     {
      if(m_log == INVALID_HANDLE)
         return;
      FileWriteString(m_log, line + "\n");
      if(!m_tester)
         FileFlush(m_log);
     }

   void              OpenLog(void)
     {
      FolderCreate(BG_DIR, FILE_COMMON);
      string header = "run_id,module,version,magic,position_id,side,lots,conviction,signal_time,signal_bid,"
                      "signal_ask,open_time,open_price,sl,tp,sl_dist,risk_money,spread_cost,close_time,close_price,"
                      "close_reason,profit,commission,swap,net,r,hold_min";
      if(m_tester)
        {
         m_log = FileOpen(BG_DIR + "\\" + m_run_id + ".csv",
                          FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
         if(m_log != INVALID_HANDLE)
            FileWriteString(m_log, header + "\n");
        }
      else
        {
         string f = BG_DIR + "\\host_" + IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)) + ".csv";
         m_log = FileOpen(f, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t',
                          CP_UTF8);
         if(m_log != INVALID_HANDLE)
           {
            if(FileSize(m_log) == 0)
               FileWriteString(m_log, header + "\n");
            FileSeek(m_log, 0, SEEK_END);
           }
        }
      if(m_log == INVALID_HANDLE)
         PrintFormat("botterter gold: cannot open the trade log (%d)", GetLastError());
     }

   string            Login(void) { return IntegerToString(AccountInfoInteger(ACCOUNT_LOGIN)); }
   // a per-account file in Common\Files\botterter_gold
   string            AcctFile(string what) { return BG_DIR + "\\" + what + "_" + Login() + ".txt"; }

   // 0 when the file does not exist, -1 when it exists and cannot be read now
   double            ReadNumber(string f)
     {
      if(!FileIsExist(f, FILE_COMMON))
         return 0.0;
      int h = FileOpen(f, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
      if(h == INVALID_HANDLE)
         return -1.0;
      double v = StringToDouble(FileReadString(h));
      FileClose(h);
      return v;
     }

   bool              WriteText(string f, string text)
     {
      int w = FileOpen(f, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
      if(w == INVALID_HANDLE)
        {
         PrintFormat("botterter gold: cannot write %s (%d)", f, GetLastError());
         return false;
        }
      FileWriteString(w, text);
      FileClose(w);
      return true;
     }

   // the balance the account stop is measured from: kept in a file so a reload (recompile) does not reset it
   // (a resume on Discord removes the file: measured from the balance at the resume then)
   double            StartBalance(void)
     {
      double bal = AccountInfoDouble(ACCOUNT_BALANCE);
      if(m_tester)
         return bal;
      string f = BG_DIR + "\\host_" + Login() + "_start.txt";
      double v = ReadNumber(f);
      if(v > 0.0)
         return v;
      if(v < 0.0)                         // unreadable now: never overwritten
         return (m_start_balance > 0.0) ? m_start_balance : bal;
      WriteText(f, D(bal, 2));
      return bal;
     }

   // an account started with a balance of 0 (funded later, found on the live account 2026-12-22): the start
   // balance and today's baselines were 0, so the account stop and the daily limits measured nothing; they are taken
   // from the first balance seen after the deposit (the peak follows the balance in LiveGuard)
   void              Funded(double equity)
     {
      double bal = AccountInfoDouble(ACCOUNT_BALANCE);
      if(m_tester || bal <= 0.0)
         return;
      if(m_start_balance <= 0.0)
         m_start_balance = StartBalance();
      if(m_day_balance <= 0.0)
        {
         m_day_balance = bal;
         m_day_equity = equity;
        }
     }

   double            DealNet(ulong d)
     {
      return HistoryDealGetDouble(d, DEAL_PROFIT) + HistoryDealGetDouble(d, DEAL_COMMISSION) +
             HistoryDealGetDouble(d, DEAL_SWAP) + HistoryDealGetDouble(d, DEAL_FEE);
     }

   // whose trade a closing deal without a magic number is: a close by hand (phone, web) has the magic 0, so it belongs
   // to the module that opened the position (2026-12-25). Selects another history: read the deals before
   long              Opener(long position_id)
     {
      if(!HistorySelectByPosition(position_id))
         return 0;
      int n = HistoryDealsTotal();
      for(int i = 0; i < n; i++)
        {
         ulong d = HistoryDealGetTicket(i);
         if(d != 0 && HistoryDealGetInteger(d, DEAL_ENTRY) == DEAL_ENTRY_IN)
            return HistoryDealGetInteger(d, DEAL_MAGIC);
        }
      return 0;
     }

   // net of the account's closed trades (buy / sell deals: profit, commission, swap, fee) since `from`, one magic
   // or every magic (-1); deposits and withdrawals are not trades
   double            TradeNet(datetime from, long magic, bool &ok)
     {
      ok = HistorySelect(from, TimeCurrent() + 86400);
      if(!ok)
         return 0.0;
      double net = 0.0, by_hand[];
      long position[];
      int n = HistoryDealsTotal();
      for(int i = 0; i < n; i++)
        {
         ulong d = HistoryDealGetTicket(i);
         if(d == 0)
            continue;
         long type = HistoryDealGetInteger(d, DEAL_TYPE);
         if(type != DEAL_TYPE_BUY && type != DEAL_TYPE_SELL)
            continue;
         long mg = HistoryDealGetInteger(d, DEAL_MAGIC);
         if(magic < 0 || mg == magic)
            net += DealNet(d);
         else
            if(mg == 0 && HistoryDealGetInteger(d, DEAL_ENTRY) != DEAL_ENTRY_IN)
              {
               int k = ArraySize(position);
               ArrayResize(position, k + 1);
               ArrayResize(by_hand, k + 1);
               position[k] = HistoryDealGetInteger(d, DEAL_POSITION_ID);
               by_hand[k] = DealNet(d);
              }
        }
      for(int k = 0; k < ArraySize(position); k++)
         if(Opener(position[k]) == magic)
            net += by_hand[k];
      return net;
     }

   // after a reload on a chart: today's losses from the deal history, so a recompile does not reset the daily
   // limits (the account's and each module's). Run again on the first ticks: before the terminal is connected the
   // server time is old and the history may be incomplete (2026-12-23). The caller clears the halts of a new day
   bool              LoadDay(datetime now)
     {
      bool ok = true;
      long day = (long)now / 86400;
      datetime d0 = (datetime)(day * 86400);
      double net = TradeNet(d0, -1, ok);
      if(!ok)
         return false;
      if(day != m_day)
         NewDay(day, now);
      m_day_balance = AccountInfoDouble(ACCOUNT_BALANCE) - net;
      m_day_equity = m_day_balance;
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         double mn = TradeNet(d0, m_slots[i].magic, ok);
         if(!ok)
            return false;
         m_slots[i].day_pnl = mn;
        }
      return true;
     }

   // the time of the last resume: botterter writes resume_<login>.txt = 0 (fx/gold/live.py resume_live), the host
   // stamps its server time into it the first time it trades by it. stamp = false only looks: a resume that was asked
   // for and not carried out yet (CheckKill, ResumeRequested) is left as it is
   datetime          Resumed(bool stamp)
     {
      string f = AcctFile("resume");
      if(!FileIsExist(f, FILE_COMMON))
         return 0;
      double v = ReadNumber(f);
      if(v < 0.0)
         return m_resumed;
      if(v == 0.0)
        {
         if(!stamp)
            return m_resumed;
         v = (double)(long)TimeCurrent();
         WriteText(f, IntegerToString((long)v));
        }
      m_resumed = (datetime)(long)v;
      return m_resumed;
     }

   // a resume asked for and not stamped yet
   bool              ResumeRequested(void)
     {
      string f = AcctFile("resume");
      return FileIsExist(f, FILE_COMMON) && ReadNumber(f) == 0.0;
     }

   // the server week (from Monday 00:00) and month of `now`, never before the last resume
   datetime          WeekStart(datetime now, bool stamp)
     {
      MqlDateTime d;
      TimeToStruct(now, d);
      int back = (d.day_of_week + 6) % 7;            // days since Monday
      datetime w = (datetime)(((long)now / 86400 - back) * 86400);
      return MathMax(w, Resumed(stamp));
     }

   datetime          MonthStart(datetime now, bool stamp)
     {
      MqlDateTime d;
      TimeToStruct(now, d);
      d.day = 1;
      d.hour = 0;
      d.min = 0;
      d.sec = 0;
      return MathMax(StructToTime(d), Resumed(stamp));
     }

   ENUM_ORDER_TYPE_FILLING Filling(int attempt)
     {
      long fm = SymbolInfoInteger(m_symbol, SYMBOL_FILLING_MODE);
      ENUM_ORDER_TYPE_FILLING modes[3];
      int n = 0;
      if((fm & SYMBOL_FILLING_FOK) == SYMBOL_FILLING_FOK)
         modes[n++] = ORDER_FILLING_FOK;
      if((fm & SYMBOL_FILLING_IOC) == SYMBOL_FILLING_IOC)
         modes[n++] = ORDER_FILLING_IOC;
      modes[n++] = ORDER_FILLING_RETURN;
      if(attempt >= n)
         return ORDER_FILLING_RETURN;
      return modes[attempt];
     }

   bool              CanSend(void)
     {
      if(m_tester)
         return true;
#ifdef BG_REAL_MONEY
      return true;
#else
      return AccountInfoInteger(ACCOUNT_TRADE_MODE) == ACCOUNT_TRADE_MODE_DEMO;
#endif
     }

   // a rehearsal build that must do nothing here: the terminal is logged in to a real account
   bool              Idle(void)
     {
#ifdef BOTTERTER_GOLD_REHEARSE
      return !CanSend() || m_taken;
#else
      return false;
#endif
     }

#ifdef BOTTERTER_GOLD_REHEARSE
   // the forward demo's host trades this account (its status file is newer than 5 minutes): with the same modules and
   // magic numbers the two would take each other's positions for their own
   bool              Taken(void)
     {
      int h = FileOpen(AcctFile("status"), FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t',
                       CP_UTF8);
      if(h == INVALID_HANDLE)
         return false;
      bool forward = false;
      long ts = 0;
      while(!FileIsEnding(h))
        {
         string line = FileReadString(h);
         if(line == "kind=forward")
            forward = true;
         if(StringFind(line, "ts_utc=") == 0)
            ts = StringToInteger(StringSubstr(line, 7));
        }
      FileClose(h);
      return forward && (long)TimeGMT() - ts < 300;
     }
#endif

   // "market closed" (10018): nothing is sent for BG_CLOSED_WAIT_S, instead of one refused order a tick
   bool              MarketClosed(void)
     {
      return m_closed_until != 0 && TimeCurrent() < m_closed_until;
     }

   void              NoteClosed(uint retcode)
     {
      if(retcode != TRADE_RETCODE_MARKET_CLOSED)
         return;
      if(!MarketClosed())
         PrintFormat("botterter gold: market closed: orders wait %d s", BG_CLOSED_WAIT_S);
      m_closed_until = TimeCurrent() + BG_CLOSED_WAIT_S;
     }

   // what every order needs before it is sent; false = res says why
   bool              MaySend(MqlTradeResult &res)
     {
      ZeroMemory(res);
      if(!CanSend())
        {
         Print("botterter gold: order refused: not a DEMO account and not a live build");
         return false;
        }
      if(MarketClosed())
        {
         res.retcode = TRADE_RETCODE_MARKET_CLOSED;
         return false;
        }
      return true;
     }

   // an entry on a chart, sent without waiting for the server's answer (2026-12-24): several modules often enter on
   // the same tick, and the second and third order of one bar filled ~0.3 worse behind the others' answers. true =
   // it left the terminal; the answer comes to Transaction
   bool              SendAsync(MqlTradeRequest &req, MqlTradeResult &res)
     {
      if(!MaySend(res))
         return false;
      req.type_filling = Filling(0);
      if(OrderSendAsync(req, res))
         return true;
      PrintFormat("botterter gold: order not sent retcode %d (%s)", res.retcode, res.comment);
      NoteClosed(res.retcode);
      return false;
     }

   bool              Send(MqlTradeRequest &req, MqlTradeResult &res)
     {
      if(!MaySend(res))
         return false;
      for(int a = 0; a < 3; a++)
        {
         req.type_filling = Filling(a);
         ZeroMemory(res);
         bool ok = OrderSend(req, res);
         if(ok && (res.retcode == TRADE_RETCODE_DONE || res.retcode == TRADE_RETCODE_PLACED ||
                   res.retcode == TRADE_RETCODE_DONE_PARTIAL))
            return true;
         if(res.retcode != TRADE_RETCODE_INVALID_FILL)
           {
            PrintFormat("botterter gold: order failed retcode %d (%s)", res.retcode, res.comment);
            NoteClosed(res.retcode);
            return false;
           }
        }
      return false;
     }

   void              Close(CGoldSlot *s, string reason)
     {
      if(s.pos_ticket == 0 || !PositionSelectByTicket(s.pos_ticket))
         return;
      if(s.close_failed != 0 && TimeCurrent() - s.close_failed < BG_RETRY_S)
         return;
      MqlTradeRequest req;
      MqlTradeResult res;
      ZeroMemory(req);
      long type = PositionGetInteger(POSITION_TYPE);
      req.action = TRADE_ACTION_DEAL;
      req.position = s.pos_ticket;
      req.symbol = m_symbol;
      req.volume = PositionGetDouble(POSITION_VOLUME);
      req.type = (type == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      req.price = (type == POSITION_TYPE_BUY) ? SymbolInfoDouble(m_symbol, SYMBOL_BID)
                                              : SymbolInfoDouble(m_symbol, SYMBOL_ASK);
      req.deviation = BG_DEVIATION;
      req.magic = (ulong)s.magic;
      req.comment = StringSubstr("bg:" + s.name, 0, 31);
      if(s.close_reason == "")
         s.close_reason = reason;
      s.close_failed = 0;
      if(!Send(req, res))
        {
         s.close_reason = "";
         s.close_failed = TimeCurrent();
        }
     }

   void              CloseAll(string reason)
     {
      for(int i = 0; i < ArraySize(m_slots); i++)
         if(m_slots[i].pos_ticket != 0)
            Close(m_slots[i], reason);
     }

   bool              AnyPosition(void)
     {
      for(int i = 0; i < ArraySize(m_slots); i++)
         if(m_slots[i].pos_ticket != 0)
            return true;
      return false;
     }

   int               Positions(void)
     {
      int n = 0;
      for(int i = 0; i < ArraySize(m_slots); i++)
         if(m_slots[i].pos_ticket != 0)
            n++;
      return n;
     }

#ifdef BG_HOST
   // positions with a GOLD-lane magic that no module of this build owns (a module the worker removed from the host,
   // or retired; the forward demo too since 2026-12-24): closed at market (their server-side stops stay until then)
   void              CloseOrphans(void)
     {
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0)
            continue;
         long mg = PositionGetInteger(POSITION_MAGIC);
         if(mg <= BG_MAGIC_BASE || mg > BG_MAGIC_BASE + 999 || PositionGetString(POSITION_SYMBOL) != m_symbol)
            continue;
         bool owned = false;
         for(int k = 0; k < ArraySize(m_slots); k++)
            if(m_slots[k].magic == mg)
              {
               owned = true;
               break;
              }
         if(owned)
            continue;
         MqlTradeRequest req;
         MqlTradeResult res;
         ZeroMemory(req);
         long type = PositionGetInteger(POSITION_TYPE);
         req.action = TRADE_ACTION_DEAL;
         req.position = t;
         req.symbol = m_symbol;
         req.volume = PositionGetDouble(POSITION_VOLUME);
         req.type = (type == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
         req.price = (type == POSITION_TYPE_BUY) ? SymbolInfoDouble(m_symbol, SYMBOL_BID)
                                                 : SymbolInfoDouble(m_symbol, SYMBOL_ASK);
         req.deviation = BG_DEVIATION;
         req.magic = (ulong)mg;
         req.comment = "bg:orphan";
         PrintFormat("botterter gold: closing position %I64u of magic %I64d: no module of this build owns it", t, mg);
         Send(req, res);
        }
     }
#endif

#ifdef BOTTERTER_GOLD_LIVE
   void              LoadPeak(void)
     {
      double bal = AccountInfoDouble(ACCOUNT_BALANCE);
      double v = ReadNumber(AcctFile("peak"));
      if(v < 0.0)                         // unreadable now: never overwritten, read again by LiveGuard
         return;
      m_peak = v;
      if(m_peak <= 0.0)
        {
         m_peak = bal;
         WriteText(AcctFile("peak"), D(m_peak, 2));
        }
     }

   // the live host stops itself: every position closed, nothing new until a human removes the halt file
   void              Halt(string reason)
     {
      m_halt = reason;
      WriteText(AcctFile("halt"), reason + "\t" + T(TimeCurrent()) + "\n");
      PrintFormat("botterter gold: LIVE HALT (%s): every position is closed; a human resumes (Discord)", reason);
      m_killed = true;
      CloseAll("halt");
     }

   // the closed trades of the week and of the month; false = no history now: what was known stays
   bool              ReadNets(datetime now, bool stamp)
     {
      bool ok_w = false, ok_m = false;
      double wn = TradeNet(WeekStart(now, stamp), -1, ok_w), mn = TradeNet(MonthStart(now, stamp), -1, ok_m);
      if(!ok_w || !ok_m)
         return false;
      m_week_net = wn;
      m_month_net = mn;
      return true;
     }

   // the account's loss limits beyond the day (human decision 2026-12-22), every BG_GUARD_S of server time
   void              LiveGuard(datetime now, double equity)
     {
      if(m_killed || now - m_guard_checked < BG_GUARD_S)
         return;
      m_guard_checked = now;
      double balance = AccountInfoDouble(ACCOUNT_BALANCE);
      if(m_peak <= 0.0)
         LoadPeak();
      if(m_peak > 0.0 && balance > m_peak)
        {
         m_peak = balance;
         WriteText(AcctFile("peak"), D(m_peak, 2));
        }
      double floating = equity - balance;
      if(!ReadNets(now, true))            // no history now: the limits keep what they knew, read again on the next tick
         m_guard_checked = 0;
      double wk_base = balance - m_week_net;
      double mo_base = balance - m_month_net;
      if(m_peak > 0.0 && equity < m_peak * (1.0 - BG_LIVE_PEAK_DD_PCT / 100.0))
         Halt(StringFormat("peak_dd: equity %.0f is %.1f%% below the balance peak %.0f", equity,
                           100.0 * (1.0 - equity / m_peak), m_peak));
      else
         if(wk_base > 0.0 && m_week_net + floating < -wk_base * BG_LIVE_WEEK_LOSS_PCT / 100.0)
            Halt(StringFormat("week_loss: %.0f this week (%.1f%% of %.0f)", m_week_net + floating,
                              100.0 * (m_week_net + floating) / wk_base, wk_base));
         else
            if(mo_base > 0.0 && m_month_net + floating < -mo_base * BG_LIVE_MONTH_LOSS_PCT / 100.0)
               Halt(StringFormat("month_loss: %.0f this month (%.1f%% of %.0f)", m_month_net + floating,
                                 100.0 * (m_month_net + floating) / mo_base, mo_base));
     }

   bool              InTrial(CGoldSlot *s) { return s.trial_closes < BG_LIVE_TRIAL_TRADES; }

   // the trial's loss budget: BG_LIVE_TRIAL_LOSS_PCT of the balance without this module's trial trades: of now while
   // it lasts, of the trial's end afterwards (0 = that balance is not known yet)
   double            TrialLimit(CGoldSlot *s)
     {
      double balance = InTrial(s) ? AccountInfoDouble(ACCOUNT_BALANCE) : s.trial_end;
      return (balance > 0.0) ? (balance - s.trial_net) * BG_LIVE_TRIAL_LOSS_PCT / 100.0 : 0.0;
     }

   // the closed trial trades, with the open one's result, have used up the budget: the module is stopped
   void              JudgeTrial(CGoldSlot *s, double floating)
     {
      double limit = TrialLimit(s);
      if(!s.trial_failed && limit > 0.0 && s.trial_net + floating <= -limit)
        {
         s.trial_failed = true;
         PrintFormat("botterter gold: LIVE TRIAL FAILED %s v%s: %.0f in its first %d closes (limit -%.0f): the module "
                     "is stopped and retired", s.name, s.version, s.trial_net + floating, s.trial_closes, limit);
        }
     }

   // the live trial (human decision 2026-12-22): each module's first BG_LIVE_TRIAL_TRADES closes on this account,
   // recounted from the deal history every BG_GUARD_S (so a reload or a restart keeps it). The deals are in time
   // order; the trial's net stops at its last close. (2026-12-25) That close is judged here, with the balance the
   // deals up to it add up to: a loss beyond the budget at the last close passed before. Only while all deals add up
   // to the account's balance: right after a start, or a deal, the history can lack some
   void              TrialLoad(datetime now)
     {
      if(now - m_trial_checked < BG_GUARD_S && m_trial_checked != 0)
         return;
      m_trial_checked = now;
      if(!HistorySelect(0, now + 86400))
         return;
      int n = HistoryDealsTotal();
      long owner[], position[];           // owner: the magic number, -1 = not a trade (a deposit, a withdrawal)
      double money[], total = 0.0;
      bool closing[];
      ArrayResize(owner, n);
      ArrayResize(position, n);
      ArrayResize(money, n);
      ArrayResize(closing, n);
      for(int i = 0; i < n; i++)
        {
         owner[i] = -1;
         position[i] = 0;
         money[i] = 0.0;
         closing[i] = false;
         ulong d = HistoryDealGetTicket(i);
         if(d == 0)
            continue;
         long type = HistoryDealGetInteger(d, DEAL_TYPE);
         if(type != DEAL_TYPE_CREDIT)      // credit is no part of the balance
            money[i] = DealNet(d);
         total += money[i];
         if(type != DEAL_TYPE_BUY && type != DEAL_TYPE_SELL)
            continue;
         owner[i] = HistoryDealGetInteger(d, DEAL_MAGIC);
         position[i] = HistoryDealGetInteger(d, DEAL_POSITION_ID);
         long entry = HistoryDealGetInteger(d, DEAL_ENTRY);
         closing[i] = (entry == DEAL_ENTRY_OUT || entry == DEAL_ENTRY_OUT_BY || entry == DEAL_ENTRY_INOUT);
        }
      bool complete = MathAbs(total - AccountInfoDouble(ACCOUNT_BALANCE)) < 1.0;
      for(int i = 0; i < n; i++)
         if(owner[i] == 0 && closing[i])
            owner[i] = Opener(position[i]);
      for(int k = 0; k < ArraySize(m_slots); k++)
        {
         CGoldSlot *s = m_slots[k];
         int closes = 0;
         double net = 0.0, balance = 0.0;
         for(int i = 0; i < n && closes < BG_LIVE_TRIAL_TRADES; i++)
           {
            balance += money[i];
            if(owner[i] != s.magic)
               continue;
            net += money[i];
            if(closing[i])
               closes++;
           }
         s.trial_closes = closes;
         s.trial_net = net;
         if(InTrial(s) || !complete)
            continue;
         s.trial_end = balance;
         JudgeTrial(s, 0.0);
        }
     }

   // every tick: a module in its trial whose closed trial net plus its open trade lost the budget is stopped (its
   // position closed, no new trade); the worker reads the status file and retires it
   void              TrialGuard(datetime now)
     {
      TrialLoad(now);
      for(int k = 0; k < ArraySize(m_slots); k++)
        {
         CGoldSlot *s = m_slots[k];
         if(s.trial_failed)
           {
            if(s.pos_ticket != 0)
               Close(s, "trial_loss");       // until it is closed (2026-12-23: it was tried once)
            continue;
           }
         if(!InTrial(s))
            continue;
         double floating = 0.0;
         if(s.pos_ticket != 0 && PositionSelectByTicket(s.pos_ticket))
            floating = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
         JudgeTrial(s, floating);
         if(s.trial_failed && s.pos_ticket != 0)
            Close(s, "trial_loss");
        }
     }

   // true when a human's new settings were read (Control.mqh)
   bool              ReadControl(void)
     {
      if(!m_control.Load())
         return false;
      PrintFormat("botterter gold: control %I64d read", m_control.Id());
      return true;
     }

   // every tick: inside a human's window everything is closed, a module a human or the daily evaluation took out is
   // closed; Close waits BG_RETRY_S after a failure, so this repeats until it is done (Control.mqh)
   void              ControlGuard(datetime now)
     {
      if(m_control.InWindow(now))
         CloseAll("manual_window");
      for(int k = 0; k < ArraySize(m_slots); k++)
         if(m_slots[k].pos_ticket != 0 && m_control.Stopped(m_slots[k].magic))
            Close(m_slots[k], "removed");
     }

   // the open positions of the GOLD lane (also one no module of this build owns), for the status file:
   // magic:side:lots:open price:sl:tp:profit with swap:open time;...
   string            PositionsText(int &others)
     {
      string out = "";
      others = 0;
      for(int i = 0; i < PositionsTotal(); i++)
        {
         if(PositionGetTicket(i) == 0)
            continue;
         long mg = PositionGetInteger(POSITION_MAGIC);
         if(mg <= BG_MAGIC_BASE || mg > BG_MAGIC_BASE + 999 || PositionGetString(POSITION_SYMBOL) != m_symbol)
           {
            others++;                      // not botterter's: never touched, but it moves the account's equity
            continue;
           }
         out += (out != "" ? ";" : "") + IntegerToString(mg) + ":" +
                (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? "buy" : "sell") + ":" +
                D(PositionGetDouble(POSITION_VOLUME), 2) + ":" + D(PositionGetDouble(POSITION_PRICE_OPEN), 3) + ":" +
                D(PositionGetDouble(POSITION_SL), 3) + ":" + D(PositionGetDouble(POSITION_TP), 3) + ":" +
                D(PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP), 2) + ":" +
                IntegerToString(PositionGetInteger(POSITION_TIME));
        }
      return out;
     }

   // what an operation from Discord waits for: when this changes, the status file is written at once
   string            StatusKey(datetime now)
     {
      string k = (m_killed ? "k" : "") + (m_day_halted ? "d" : "") + (m_control.InWindow(now) ? "w" : "") +
                 IntegerToString(m_control.Id()) + ":" + IntegerToString(TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)) +
                 IntegerToString(TerminalInfoInteger(TERMINAL_CONNECTED));
      for(int i = 0; i < PositionsTotal(); i++)
         k += "," + IntegerToString((long)PositionGetTicket(i));
      return k;
     }

   // magic:closes:net:limit:state;... for the status file (state trial | passed | failed)
   string            TrialText(void)
     {
      string out = "";
      for(int k = 0; k < ArraySize(m_slots); k++)
        {
         CGoldSlot *s = m_slots[k];
         string st = s.trial_failed ? "failed" : (s.trial_end > 0.0 ? "passed" : "trial");
         out += (k > 0 ? ";" : "") + IntegerToString(s.magic) + ":" + IntegerToString(s.trial_closes) + ":" +
                D(s.trial_net, 2) + ":" + D(TrialLimit(s), 2) + ":" + st;
        }
      return out;
     }
#endif

   // botterter_gold\status_<login>.txt (charts only): what the ops service shows and alerts on
   void              WriteStatus(bool force)
     {
      if(m_tester || m_probe || m_taken)
         return;
      datetime gmt = TimeGMT();
      datetime now = TimeCurrent();
#ifdef BOTTERTER_GOLD_LIVE
      string key = StatusKey(now);
      if(key != m_status_key)
         force = true;
      m_status_key = key;
#endif
      if(!force && m_status_written != 0 && gmt - m_status_written < BG_STATUS_S)
         return;
      m_status_written = gmt;
#ifdef BOTTERTER_GOLD_LIVE
      int others = 0;
      string open_positions = PositionsText(others);
      // LiveGuard does not run while the host is stopped, nor before the first tick after a start (a closed market)
      if(now > 0 && (m_killed || m_guard_checked == 0))
         ReadNets(now, false);
#endif
      long mode = AccountInfoInteger(ACCOUNT_TRADE_MODE);
      datetime nf = 0, nt = 0;
      bool nm = false;
      bool has_next = m_news.NextWindow(now, nf, nt, nm);
      string s = "kind=" + BG_KIND + "\n" +
                 "build=" + m_run_id + "\n" +
                 "build_hash=" + m_build_hash + "\n" +
                 "limits=" + BG_LIMITS_HASH + "\n" +
                 "ts_utc=" + IntegerToString((long)gmt) + "\n" +
                 "server_time=" + IntegerToString((long)now) + "\n" +
                 "login=" + Login() + "\n" +
                 "trade_mode=" + (mode == ACCOUNT_TRADE_MODE_DEMO ? "demo" : (mode == ACCOUNT_TRADE_MODE_REAL ? "real" : "contest")) + "\n" +
                 "currency=" + AccountInfoString(ACCOUNT_CURRENCY) + "\n" +
                 "connected=" + (TerminalInfoInteger(TERMINAL_CONNECTED) ? "1" : "0") + "\n" +
                 "terminal_trade_allowed=" + (TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) ? "1" : "0") + "\n" +
                 "ea_trade_allowed=" + (MQLInfoInteger(MQL_TRADE_ALLOWED) ? "1" : "0") + "\n" +
                 "modules=" + IntegerToString(ArraySize(m_slots)) + "\n" +
                 "positions=" + IntegerToString(Positions()) + "\n" +
                 "balance=" + D(AccountInfoDouble(ACCOUNT_BALANCE), 2) + "\n" +
                 "equity=" + D(AccountInfoDouble(ACCOUNT_EQUITY), 2) + "\n" +
                 "start_balance=" + D(m_start_balance, 2) + "\n" +
                 "peak=" + D(m_peak, 2) + "\n" +
                 "day_start_balance=" + D(m_day_balance, 2) + "\n" +
                 "week_net=" + D(m_week_net, 2) + "\n" +
                 "month_net=" + D(m_month_net, 2) + "\n" +
                 "killed=" + (m_killed ? "1" : "0") + "\n" +
                 "halt=" + m_halt + "\n" +
                 "stopped=" + (m_stopped ? "1" : "0") + "\n" +
                 "day_halted=" + (m_day_halted ? "1" : "0") + "\n" +
                 "news_ok=" + (m_news.Blocked(now) ? "0" : "1") + "\n" +
#ifdef BG_HOST
                 "price_ok=" + (m_price_ok ? "1" : "0") + "\n" +
#endif
                 "news_window=" + (m_news.InWindow(now) ? "1" : "0") + "\n" +
                 "next_news_from=" + (has_next ? IntegerToString((long)nf) : "") + "\n" +
                 "next_news_to=" + (has_next ? IntegerToString((long)nt) : "") + "\n" +
                 "next_news_major=" + (has_next && nm ? "1" : "0") + "\n" +
#ifdef BOTTERTER_GOLD_LIVE
                 "day_start_equity=" + D(m_day_equity, 2) + "\n" +
                 "trial=" + TrialText() + "\n" +
                 m_control.Text(now) +
                 "skip_manual=" + IntegerToString(m_skip_manual) + "\n" +
                 "pos=" + open_positions + "\n" +
                 "other_positions=" + IntegerToString(others) + "\n" +
#endif
                 "end=1\n";
      string f = AcctFile("status");
      if(WriteText(f + ".tmp", s))
         FileMove(f + ".tmp", FILE_COMMON, f, FILE_COMMON | FILE_REWRITE);
     }

   // what a trade counts in the open-risk cap: the money lost if its stop is hit now. (human decision 2026-12-24) On
   // the live account one that was opened above its risk per trade, because there is no smaller lot, counts as that
   // risk per trade: with its full risk the cap would refuse it, or the next entries, for the small balance after all
   double            CapRisk(double risk_now, double risk_opened, double conviction, double balance)
     {
#ifdef BOTTERTER_GOLD_LIVE
      double meant = balance * BG_RISK_PER_TRADE_PCT / 100.0 * conviction;
      if(risk_opened > meant)
         return MathMin(risk_now, meant);
#endif
      return risk_now;
     }

   // the open risk of every module (CapRisk), with the entries sent and not seen yet
   double            OpenRisk(double balance)
     {
      double total = 0.0;
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         CGoldSlot *s = m_slots[i];
         if(s.pos_ticket == 0 && s.awaiting)
            total += CapRisk(s.risk_money, s.risk_money, s.entry.conviction, balance);
         if(s.pos_ticket == 0 || !PositionSelectByTicket(s.pos_ticket))
            continue;
         double px = PositionGetDouble(POSITION_PRICE_CURRENT);
         double sl = PositionGetDouble(POSITION_SL);
         if(sl <= 0.0)
            continue;
         total += CapRisk(m_risk.RiskMoney(MathAbs(px - sl), PositionGetDouble(POSITION_VOLUME)), s.risk_money,
                          s.entry.conviction, balance);
        }
      return total;
     }

   // a position left from before a reload (2026-12-23): its stop distance, lots and risk come from the position
   // itself, so the trade log keeps its R (they were 0 before). A stop already trailed to the profit side gives no
   // risk (R stays out of the figures in Python); one trailed part of the way gives a smaller distance than at entry.
   void              Adopt(CGoldSlot *s)
     {
      s.dir = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
      double px_open = PositionGetDouble(POSITION_PRICE_OPEN);
      double psl = PositionGetDouble(POSITION_SL);
      double ptp = PositionGetDouble(POSITION_TP);
      s.lots = PositionGetDouble(POSITION_VOLUME);
      double sl_dist = (psl > 0.0) ? s.dir * (px_open - psl) : 0.0;
      if(sl_dist > 0.0)
        {
         s.sl_dist = sl_dist;
         s.entry.sl_dist = sl_dist;
         s.risk_money = m_risk.RiskMoney(sl_dist, s.lots);
        }
      if(ptp > 0.0 && s.dir * (ptp - px_open) > 0.0)
         s.entry.tp_dist = s.dir * (ptp - px_open);
      PrintFormat("botterter gold: adopted the position %I64d of %s (stop distance %.3f, risk %.0f)",
                  PositionGetInteger(POSITION_IDENTIFIER), s.name, s.sl_dist, s.risk_money);
     }

   // ---- the open trade's plan on disk (charts, 2026-12-23): what the position itself does not carry
   string            PosFile(CGoldSlot *s) { return BG_DIR + "\\pos_" + Login() + "_" + IntegerToString(s.magic) + ".txt"; }

   void              SavePos(CGoldSlot *s)
     {
      if(m_tester || m_probe || s.pos_ticket == 0)
         return;
      WriteText(PosFile(s), IntegerToString((long)s.pos_ticket) + "|" + IntegerToString(s.pos_id) + "|" +
                IntegerToString(s.dir) + "|" + D(s.lots, 2) + "|" + D(s.sl_dist, 5) + "|" + D(s.risk_money, 2) + "|" +
                D(s.spread_cost, 2) + "|" + D(s.best_price, 5) + "|" + IntegerToString((long)s.signal_time) + "|" +
                D(s.signal_bid, 5) + "|" + D(s.signal_ask, 5) + "|" + D(s.entry.sl_dist, 5) + "|" +
                D(s.entry.tp_dist, 5) + "|" + D(s.entry.trail_dist, 5) + "|" + IntegerToString(s.entry.max_hold_min) +
                "|" + D(s.entry.conviction, 4) + "|end");
     }

   void              DropPos(CGoldSlot *s)
     {
      if(!m_tester && !m_probe && FileIsExist(PosFile(s), FILE_COMMON))
         FileDelete(PosFile(s), FILE_COMMON);
     }

   // before the first Sync after a start: Sync then finds the position open, or logs it as closed meanwhile
   void              RestorePos(CGoldSlot *s)
     {
      if(m_tester || m_probe || !FileIsExist(PosFile(s), FILE_COMMON))
         return;
      int h = FileOpen(PosFile(s), FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
      if(h == INVALID_HANDLE)
         return;
      string f[];
      int n = StringSplit(FileReadString(h), '|', f);
      FileClose(h);
      if(n != 17 || f[16] != "end")
         return;
      s.pos_ticket = (ulong)StringToInteger(f[0]);
      s.pos_id = StringToInteger(f[1]);
      s.dir = (int)StringToInteger(f[2]);
      s.lots = StringToDouble(f[3]);
      s.sl_dist = StringToDouble(f[4]);
      s.risk_money = StringToDouble(f[5]);
      s.spread_cost = StringToDouble(f[6]);
      s.best_price = StringToDouble(f[7]);
      s.signal_time = (datetime)StringToInteger(f[8]);
      s.signal_bid = StringToDouble(f[9]);
      s.signal_ask = StringToDouble(f[10]);
      s.entry.sl_dist = StringToDouble(f[11]);
      s.entry.tp_dist = StringToDouble(f[12]);
      s.entry.trail_dist = StringToDouble(f[13]);
      s.entry.max_hold_min = (int)StringToInteger(f[14]);
      s.entry.conviction = StringToDouble(f[15]);
      PrintFormat("botterter gold: restored the trade %I64d of %s (stop distance %.3f, risk %.0f, hold %d min, trail "
                  "%.3f)", s.pos_id, s.name, s.sl_dist, s.risk_money, s.entry.max_hold_min, s.entry.trail_dist);
     }

   // one line per skipped entry signal in botterter_gold\skips_<login>.csv (charts only, 2026-12-23): the forward
   // evaluation counts them per module (a shared account's open-risk cap or daily stop skips one module's trades
   // because of the others)
   void              SkipLog(CGoldSlot *s, string reason, datetime now)
     {
      if(m_tester || m_probe)
         return;
      string f = BG_DIR + "\\skips_" + Login() + ".csv";
      int h = FileOpen(f, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
      if(h == INVALID_HANDLE)
         return;
      if(FileSize(h) == 0)
         FileWriteString(h, "run_id,module,version,magic,time,reason\n");
      FileSeek(h, 0, SEEK_END);
      FileWriteString(h, m_run_id + "," + s.name + "," + s.version + "," + IntegerToString(s.magic) + "," + T(now) +
                      "," + reason + "\n");
      FileClose(h);
     }

   // the module's position: adopt a new one, finalize a closed one
   void              Sync(CGoldSlot *s)
     {
      ulong found = 0;
      for(int i = PositionsTotal() - 1; i >= 0; i--)
        {
         ulong t = PositionGetTicket(i);
         if(t == 0)
            continue;
         if(PositionGetInteger(POSITION_MAGIC) == s.magic && PositionGetString(POSITION_SYMBOL) == m_symbol)
           {
            found = t;
            break;
           }
        }
      if(found != 0)
        {
         if(s.pos_ticket != found)
           {
            if(s.pos_ticket != 0)
               Finalize(s, true);
            s.pos_ticket = found;
            s.pos_id = PositionGetInteger(POSITION_IDENTIFIER);
            s.awaiting = false;
            // Finalize above selects history deals only: the position is still selected
            if(s.dir == 0)               // adopted after a restart: what the framework did not send itself
               Adopt(s);
            double vol = PositionGetDouble(POSITION_VOLUME);
            if(s.lots > 0.0 && MathAbs(vol - s.lots) > 1e-6)      // partly filled: the risk of what was filled
              {
               s.risk_money *= vol / s.lots;
               s.spread_cost *= vol / s.lots;
               s.lots = vol;
              }
            s.best_price = PositionGetDouble(POSITION_PRICE_OPEN);
            SavePos(s);
           }
         s.final_since = 0;
         return;
        }
      if(s.pos_ticket != 0)
         Finalize(s, false);
      else
         if(s.awaiting && TimeCurrent() - s.awaiting_since > 30)
            s.ClearTrade();
     }

   string            ReasonOf(long r)
     {
      if(r == DEAL_REASON_SL)
         return "sl";
      if(r == DEAL_REASON_TP)
         return "tp";
      if(r == DEAL_REASON_SO)
         return "stop_out";
      return "other";
     }

   // one CSV row for the module's closed position. On a chart the closing deal can arrive after the position is gone
   // (or the terminal is not connected yet): the row waits for it (a row with a wrong net was logged before 2026-12-23),
   // no new trade of the module meanwhile. Without it after BG_HISTORY_WAIT_S (or forced): no row
   void              Finalize(CGoldSlot *s, bool force)
     {
      double profit = 0.0, commission = 0.0, swap = 0.0;
      double open_px = 0.0, close_px = 0.0, in_vol = 0.0, out_vol = 0.0;
      datetime open_t = 0, close_t = 0;
      long last_reason = -1;
      if(s.pos_id != 0 && HistorySelectByPosition(s.pos_id))
        {
         for(int i = 0; i < HistoryDealsTotal(); i++)
           {
            ulong d = HistoryDealGetTicket(i);
            if(d == 0)
               continue;
            long dentry = HistoryDealGetInteger(d, DEAL_ENTRY);
            double vol = HistoryDealGetDouble(d, DEAL_VOLUME);
            double px = HistoryDealGetDouble(d, DEAL_PRICE);
            profit += HistoryDealGetDouble(d, DEAL_PROFIT);
            commission += HistoryDealGetDouble(d, DEAL_COMMISSION) + HistoryDealGetDouble(d, DEAL_FEE);
            swap += HistoryDealGetDouble(d, DEAL_SWAP);
            if(dentry == DEAL_ENTRY_IN)
              {
               open_px += px * vol;
               in_vol += vol;
               if(open_t == 0)
                  open_t = (datetime)HistoryDealGetInteger(d, DEAL_TIME);
              }
            else
              {
               close_px += px * vol;
               out_vol += vol;
               close_t = (datetime)HistoryDealGetInteger(d, DEAL_TIME);
               last_reason = HistoryDealGetInteger(d, DEAL_REASON);
              }
           }
        }
      if(!m_tester && (in_vol <= 0.0 || out_vol < in_vol - 1e-6))
        {
         if(s.final_since == 0)
            s.final_since = TimeGMT();
         if(!force && TimeGMT() - s.final_since < BG_HISTORY_WAIT_S)
            return;
         PrintFormat("botterter gold: the closing deal of position %I64d (%s) is not in the history: no log row",
                     s.pos_id, s.name);
         DropPos(s);
         s.ClearTrade();
         return;
        }
      if(in_vol > 0.0)
         open_px /= in_vol;
      if(out_vol > 0.0)
         close_px /= out_vol;
      double net = profit + commission + swap;
      string reason = s.close_reason;
      if(last_reason == DEAL_REASON_SL || last_reason == DEAL_REASON_TP || last_reason == DEAL_REASON_SO ||
         reason == "")
         reason = ReasonOf(last_reason);
      double r = (s.risk_money > 0.0) ? net / s.risk_money : 0.0;
      double hold = (close_t > open_t && open_t > 0) ? (double)(close_t - open_t) / 60.0 : 0.0;
      double sl = 0.0, tp = 0.0;
      if(s.dir != 0 && open_px > 0.0)
        {
         sl = open_px - s.dir * s.entry.sl_dist;
         tp = open_px + s.dir * s.entry.tp_dist;
        }
      Log(m_run_id + "," + s.name + "," + s.version + "," + IntegerToString(s.magic) + "," +
          IntegerToString(s.pos_id) + "," + (s.dir > 0 ? "buy" : "sell") + "," + D(in_vol, 2) + "," +
          D(s.entry.conviction, 3) + "," + (s.signal_time > 0 ? T(s.signal_time) : "") + "," + D(s.signal_bid, 3) +
          "," + D(s.signal_ask, 3) + "," + (open_t > 0 ? T(open_t) : "") + "," + D(open_px, 3) + "," + D(sl, 3) +
          "," + D(tp, 3) + "," + D(s.sl_dist, 3) + "," + D(s.risk_money, 2) + "," + D(s.spread_cost, 2) + "," +
          (close_t > 0 ? T(close_t) : "") + "," + D(close_px, 3) + "," + reason + "," + D(profit, 2) + "," +
          D(commission, 2) + "," + D(swap, 2) + "," + D(net, 2) + "," + D(r, 4) + "," + D(hold, 1));
      m_trades++;
      m_net += net;
      bool ok = false;
      double today = m_tester ? 0.0 : TradeNet((datetime)(m_day * 86400), s.magic, ok);
      s.day_pnl = ok ? today : s.day_pnl + net;   // charts: from the deals (a trade closed before a reload counts once)
      DropPos(s);
      s.ClearTrade();
     }

   void              FillContext(CGoldSlot *s, datetime now, double bid, double ask)
     {
      s.ctx.server_time = now;
      s.ctx.bid = bid;
      s.ctx.ask = ask;
      s.ctx.spread = ask - bid;
      s.ctx.spread_median = m_risk.MedianSpread();
      s.ctx.point = SymbolInfoDouble(m_symbol, SYMBOL_POINT);
      s.ctx.tick_size = SymbolInfoDouble(m_symbol, SYMBOL_TRADE_TICK_SIZE);
      s.ctx.digits = (int)SymbolInfoInteger(m_symbol, SYMBOL_DIGITS);
      s.ctx.bar_time = iTime(m_symbol, s.tf, 1);
      s.ctx.position = 0;
      s.ctx.position_price = 0.0;
      s.ctx.position_time = 0;
      s.ctx.position_sl = 0.0;
      s.ctx.position_tp = 0.0;
      if(s.pos_ticket != 0 && PositionSelectByTicket(s.pos_ticket))
        {
         s.ctx.position = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? 1 : -1;
         s.ctx.position_price = PositionGetDouble(POSITION_PRICE_OPEN);
         s.ctx.position_time = (datetime)PositionGetInteger(POSITION_TIME);
         s.ctx.position_sl = PositionGetDouble(POSITION_SL);
         s.ctx.position_tp = PositionGetDouble(POSITION_TP);
        }
     }

   void              Trail(CGoldSlot *s, double bid, double ask)
     {
      if(s.entry.trail_dist <= 0.0 || s.pos_ticket == 0 || !PositionSelectByTicket(s.pos_ticket))
         return;
      if(MarketClosed() || (s.trail_failed != 0 && TimeCurrent() - s.trail_failed < BG_RETRY_S))
         return;
      double point = SymbolInfoDouble(m_symbol, SYMBOL_POINT);
      double stops = (double)SymbolInfoInteger(m_symbol, SYMBOL_TRADE_STOPS_LEVEL) * point;
      double step = MathMax(MathMax(s.entry.trail_dist * 0.2, stops), 10 * point);
      double sl = PositionGetDouble(POSITION_SL);
      double tp = PositionGetDouble(POSITION_TP);
      int digits = (int)SymbolInfoInteger(m_symbol, SYMBOL_DIGITS);
      double new_sl = 0.0;
      if(s.dir > 0)
        {
         s.best_price = MathMax(s.best_price, bid);
         new_sl = NormalizeDouble(s.best_price - s.entry.trail_dist, digits);
         if(new_sl < sl + step || new_sl > bid - stops)
            return;
        }
      else
        {
         s.best_price = (s.best_price <= 0.0) ? ask : MathMin(s.best_price, ask);
         new_sl = NormalizeDouble(s.best_price + s.entry.trail_dist, digits);
         if((sl > 0.0 && new_sl > sl - step) || new_sl < ask + stops)
            return;
        }
      MqlTradeRequest req;
      MqlTradeResult res;
      ZeroMemory(req);
      req.action = TRADE_ACTION_SLTP;
      req.position = s.pos_ticket;
      req.symbol = m_symbol;
      req.sl = new_sl;
      req.tp = tp;
      req.magic = (ulong)s.magic;
      if(!CanSend())
         return;
      ZeroMemory(res);
      if(!OrderSend(req, res))
        {
         PrintFormat("botterter gold: trailing stop of %s failed (%d)", s.name, res.retcode);
         s.trail_failed = TimeCurrent();
         NoteClosed(res.retcode);
        }
      else
        {
         s.trail_failed = 0;
         SavePos(s);
        }
     }

   // no answer from the server: the order may still have been filled
   bool              MayFill(uint retcode)
     {
      return retcode == TRADE_RETCODE_TIMEOUT || retcode == TRADE_RETCODE_CONNECTION;
     }

   // an entry that did not wait was refused, and may be filled when it is sent again
   bool              MayResend(uint retcode)
     {
      if(retcode == TRADE_RETCODE_INVALID_FILL)
         m_async = false;                     // Send tries every filling mode: from now on it sends the entries
#ifdef BOTTERTER_GOLD_LIVE
      if(m_control.Paused() || m_control.InWindow(TimeCurrent()))
         return false;                        // held by a human since it was sent
#endif
      return !m_killed && !m_stopped && !m_day_halted &&
             (retcode == TRADE_RETCODE_INVALID_FILL || retcode == TRADE_RETCODE_REQUOTE ||
              retcode == TRADE_RETCODE_PRICE_CHANGED || retcode == TRADE_RETCODE_PRICE_OFF ||
              retcode == TRADE_RETCODE_TOO_MANY_REQUESTS);
     }

   // the same entry at the price of now, waiting for the answer this time
   bool              Resend(MqlTradeRequest &req, MqlTradeResult &res)
     {
      req.price = SymbolInfoDouble(m_symbol, req.type == ORDER_TYPE_BUY ? SYMBOL_ASK : SYMBOL_BID);
      return Send(req, res);
     }

   // a new position for module s; every check happened before
   void              Open(CGoldSlot *s, int dir, GoldIntent &it, datetime now, double bid, double ask)
     {
      double point = SymbolInfoDouble(m_symbol, SYMBOL_POINT);
      int digits = (int)SymbolInfoInteger(m_symbol, SYMBOL_DIGITS);
      double stops = (double)SymbolInfoInteger(m_symbol, SYMBOL_TRADE_STOPS_LEVEL) * point;
      double sl_dist = MathMax(it.sl_dist, stops + point);
      double tp_dist = MathMax(it.tp_dist, stops + point);
      double conviction = MathMax(0.0, MathMin(1.0, it.conviction));
      double balance = AccountInfoDouble(ACCOUNT_BALANCE);
      double lots = m_risk.Lots(sl_dist, conviction, balance, m_fixed_lots);
      if(lots <= 0.0)
        {
         m_skip_lots++;
         SkipLog(s, m_risk.Priced() ? "lots" : "no_price", now);
         return;
        }
      double risk = m_risk.RiskMoney(sl_dist, lots);
      if(risk <= 0.0)                         // the loss at the stop cannot be priced: no R, no risk cap
        {
         m_skip_lots++;
         SkipLog(s, "no_price", now);
         return;
        }
#ifndef BOTTERTER_GOLD_FORWARD                 // the forward demo: no module stops another one (2026-12-24)
      double cap = balance * BG_MAX_OPEN_RISK_PCT / 100.0 * (1.0 + 1e-9);     // three trades of exactly 1 % fit in 3 %
      if(m_fixed_lots <= 0.0 && OpenRisk(balance) + CapRisk(risk, risk, conviction, balance) > cap)
        {
         m_skip_risk++;
         SkipLog(s, "open_risk", now);
         return;
        }
#endif
      double px = (dir > 0) ? ask : bid;
      MqlTradeRequest req;
      MqlTradeResult res;
      ZeroMemory(req);
      req.action = TRADE_ACTION_DEAL;
      req.symbol = m_symbol;
      req.volume = lots;
      req.type = (dir > 0) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      req.price = px;
      req.sl = NormalizeDouble(px - dir * sl_dist, digits);
      req.tp = NormalizeDouble(px + dir * tp_dist, digits);
      req.deviation = BG_DEVIATION;
      req.magic = (ulong)s.magic;
      req.comment = StringSubstr("bg:" + s.name, 0, 31);
      bool waited = !m_async;
      bool sent = waited ? Send(req, res) : SendAsync(req, res);
      if(!sent && !waited && MayResend(res.retcode))          // the terminal itself refused it
        {
         waited = true;
         sent = Resend(req, res);
        }
      if(!sent)
        {
         m_send_failed++;
         // no answer: the order may still fill, so its plan is kept until the position shows up (30 s)
         if(!MayFill(res.retcode))
           {
            SkipLog(s, "order_failed", now);
            return;
           }
        }
      s.ClearTrade();
      s.awaiting = true;
      s.awaiting_since = now;
      s.request_id = waited ? -1 : (long)res.request_id;
      s.dir = dir;
      s.entry = it;
      s.entry.sl_dist = sl_dist;
      s.entry.tp_dist = tp_dist;
      s.entry.conviction = conviction;
      s.signal_time = now;
      s.signal_bid = bid;
      s.signal_ask = ask;
      s.sl_dist = sl_dist;
      s.lots = lots;
      s.risk_money = risk;
      s.spread_cost = m_risk.RiskMoney(ask - bid, lots);
      s.best_price = px;
      Sync(s);
     }

   bool              EntryAllowed(CGoldSlot *s, GoldIntent &it, datetime now, double spread)
     {
      if(it.sl_dist <= 0.0 || it.tp_dist <= 0.0 || it.conviction <= 0.0)
        {
         m_skip_invalid++;
         SkipLog(s, "invalid", now);
         return false;
        }
#ifdef BOTTERTER_GOLD_LIVE
      string held = m_control.Holds(s.magic, now);
      if(held != "")
        {
         m_skip_manual++;
         SkipLog(s, held, now);
         return false;
        }
#endif
      if(m_day_halted || s.day_halted || s.trial_failed)
        {
         m_skip_loss++;
         SkipLog(s, m_day_halted ? "account_loss" : (s.trial_failed ? "trial_failed" : "module_loss"), now);
         return false;
        }
      if(!m_risk.EntryClockOk(now))
        {
         m_skip_clock++;
         SkipLog(s, "clock", now);
         return false;
        }
      if(m_news.InWindow(now) || m_news.Blocked(now))
        {
         m_skip_news++;
         SkipLog(s, "news", now);
         return false;
        }
      if(!m_risk.SpreadOk(spread, SymbolInfoDouble(m_symbol, SYMBOL_POINT)))
        {
         m_skip_spread++;
         SkipLog(s, "spread", now);
         return false;
        }
      return true;
     }

   void              Act(CGoldSlot *s, GoldIntent &it, datetime now, double bid, double ask)
     {
      if(it.action == BG_NONE)
         return;
      if(it.action == BG_CLOSE)
        {
         if(s.pos_ticket != 0)
            Close(s, "signal");
         return;
        }
      int dir = (it.action == BG_BUY) ? 1 : -1;
      if(s.pos_ticket != 0 || s.awaiting)
        {
         if(s.dir == dir)
            return;                      // already in that direction
         if(s.pos_ticket != 0)
            Close(s, "reverse");
         Sync(s);
         if(s.pos_ticket != 0 || s.awaiting)
            return;                      // the close did not go through: no new position this bar
        }
      if(!EntryAllowed(s, it, now, ask - bid))
         return;
      Open(s, dir, it, now, bid, ask);
     }

   // one module on one tick: its daily limit, its open trade, and its signal when a bar closed
   void              Work(CGoldSlot *s, datetime now, double bid, double ask)
     {
      // the module's loss today (closed trades + the open one) against its daily limit
      if(!s.day_halted)
        {
         double floating = 0.0;
         if(s.pos_ticket != 0 && PositionSelectByTicket(s.pos_ticket))
            floating = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
         if(s.day_pnl + floating < -m_day_balance * BG_USE_MODULE_DAY_PCT / 100.0)
            s.day_halted = true;
        }
      FillContext(s, now, bid, ask);
      if(s.pos_ticket != 0)
        {
         int hold = m_risk.HoldMinutes(s.entry.max_hold_min, s.overnight);
         if(s.ctx.position_time > 0 && now - s.ctx.position_time >= hold * 60)
            Close(s, "time");
         else
           {
            Trail(s, bid, ask);
            GoldIntent manage;
            manage.Reset();
            s.sig.OnTickManage(s.ctx, manage);
            if(manage.action == BG_CLOSE)
               Close(s, "manage");
           }
        }
      datetime bar0 = iTime(m_symbol, s.tf, 0);
      if(!m_tester && s.last_bar == 0)    // no bars yet at the start: the running bar is not a new one
         s.last_bar = bar0;
      if(bar0 != s.last_bar && bar0 > 0)
        {
         s.last_bar = bar0;
         FillContext(s, now, bid, ask);
         GoldIntent it;
         it.Reset();
         s.sig.OnBar(s.ctx, it);
         Act(s, it, now, bid, ask);
        }
     }

   void              NewDay(long day, datetime now)
     {
      m_day = day;
      m_day_equity = AccountInfoDouble(ACCOUNT_EQUITY);
      m_day_balance = AccountInfoDouble(ACCOUNT_BALANCE);
      m_day_halted = false;
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         m_slots[i].day = day;
         m_slots[i].day_pnl = 0.0;
         m_slots[i].day_halted = false;
        }
     }

   void              CountTick(datetime now)
     {
      long day = (long)now / 86400;
      int n = ArraySize(m_days);
      if(n == 0 || m_days[n - 1] != day)
        {
         ArrayResize(m_days, n + 1, 4096);
         ArrayResize(m_day_ticks, n + 1, 4096);
         m_days[n] = day;
         m_day_ticks[n] = 0;
         n++;
        }
      m_day_ticks[n - 1]++;
      if(m_first_tick == 0)
         m_first_tick = now;
      m_last_tick = now;
     }

   int               Violations(void)
     {
      int v = 0;
      for(int i = 0; i < ArraySize(m_slots); i++)
         v += m_slots[i].ctx.Violations();
      return v;
     }

   void              WriteTesterFiles(void)
     {
      if(!m_tester || m_summary_done)
         return;
      m_summary_done = true;
      int h = FileOpen(BG_DIR + "\\" + m_run_id + "_daily.csv",
                       FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON, '\t', CP_UTF8);
      if(h != INVALID_HANDLE)
        {
         FileWriteString(h, "day,ticks\n");
         for(int i = 0; i < ArraySize(m_days); i++)
            FileWriteString(h, TimeToString((datetime)(m_days[i] * 86400), TIME_DATE) + "," +
                            IntegerToString(m_day_ticks[i]) + "\n");
         FileClose(h);
        }
      h = FileOpen(BG_DIR + "\\" + m_run_id + "_summary.csv", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON, '\t',
                   CP_UTF8);
      if(h == INVALID_HANDLE)
         return;
      string name = (ArraySize(m_slots) > 0) ? m_slots[0].name : "";
      string version = (ArraySize(m_slots) > 0) ? m_slots[0].version : "";
      FileWriteString(h, "key,value\n");
      FileWriteString(h, "run_id," + m_run_id + "\n");
      FileWriteString(h, "module," + name + "\n");
      FileWriteString(h, "version," + version + "\n");
      FileWriteString(h, "build_hash," + m_build_hash + "\n");
      FileWriteString(h, "framework_version," + BG_FRAMEWORK_VERSION + "\n");
      FileWriteString(h, "limits_hash," + BG_LIMITS_HASH + "\n");
      FileWriteString(h, "probe," + (m_probe ? "1" : "0") + "\n");
      FileWriteString(h, "days," + IntegerToString(ArraySize(m_days)) + "\n");
      FileWriteString(h, "first_tick," + (m_first_tick > 0 ? T(m_first_tick) : "") + "\n");
      FileWriteString(h, "last_tick," + (m_last_tick > 0 ? T(m_last_tick) : "") + "\n");
      FileWriteString(h, "trades," + IntegerToString(m_trades) + "\n");
      FileWriteString(h, "net," + D(m_net, 2) + "\n");
      FileWriteString(h, "tester_net," + D(TesterStatistics(STAT_PROFIT), 2) + "\n");
      FileWriteString(h, "tester_trades," + D(TesterStatistics(STAT_TRADES), 0) + "\n");
      FileWriteString(h, "start_balance," + D(m_start_balance, 2) + "\n");
      FileWriteString(h, "end_balance," + D(AccountInfoDouble(ACCOUNT_BALANCE), 2) + "\n");
      FileWriteString(h, "violations," + IntegerToString(Violations()) + "\n");
      FileWriteString(h, "news_releases," + IntegerToString(m_news.Count()) + "\n");
      FileWriteString(h, "skip_spread," + IntegerToString(m_skip_spread) + "\n");
      FileWriteString(h, "skip_news," + IntegerToString(m_skip_news) + "\n");
      FileWriteString(h, "skip_clock," + IntegerToString(m_skip_clock) + "\n");
      FileWriteString(h, "skip_loss," + IntegerToString(m_skip_loss) + "\n");
      FileWriteString(h, "skip_risk," + IntegerToString(m_skip_risk) + "\n");
      FileWriteString(h, "skip_lots," + IntegerToString(m_skip_lots) + "\n");
      FileWriteString(h, "skip_invalid," + IntegerToString(m_skip_invalid) + "\n");
      FileWriteString(h, "send_failed," + IntegerToString(m_send_failed) + "\n");
      FileWriteString(h, "end,1\n");
      FileClose(h);
     }

public:
                     CGoldFramework(void)
     {
      m_symbol = "";
      m_run_id = "";
      m_build_hash = "";
      m_tester = false;
      m_async = false;
      m_probe = false;
      m_stopped = false;
      m_killed = false;
      m_kill_checked = 0;
      m_fixed_lots = 0.0;
      m_start_balance = 0.0;
      m_day = 0;
      m_day_equity = 0.0;
      m_day_balance = 0.0;
      m_day_halted = false;
      m_log = INVALID_HANDLE;
      m_trades = 0;
      m_net = 0.0;
      m_first_tick = 0;
      m_last_tick = 0;
      m_summary_done = false;
      m_skip_spread = 0;
      m_skip_news = 0;
      m_skip_clock = 0;
      m_skip_loss = 0;
      m_skip_risk = 0;
      m_skip_manual = 0;
      m_skip_lots = 0;
      m_skip_invalid = 0;
      m_send_failed = 0;
      m_closed_until = 0;
      m_peak = 0.0;
      m_week_net = 0.0;
      m_month_net = 0.0;
      m_guard_checked = 0;
      m_trial_checked = 0;
      m_status_written = 0;
      m_day_reloads = 0;
      m_day_reload_at = 0;
      m_resumed = 0;
      m_halt = "";
      m_status_key = "";
      m_taken = false;
      m_price_ok = true;
     }

   // takes ownership of sig (deleted in Deinit, or here when false is returned)
   bool              Add(CGoldSignal *sig, string name, string version, ENUM_TIMEFRAMES tf, long magic,
                         bool overnight = false)
     {
      if(CheckPointer(sig) == POINTER_INVALID)
         return false;
      int n = ArraySize(m_slots);
      for(int i = 0; i < n; i++)
         if(m_slots[i].magic == magic)
           {
            PrintFormat("botterter gold: magic %I64d used twice", magic);
            delete sig;
            return false;
           }
      ArrayResize(m_slots, n + 1);
      m_slots[n] = new CGoldSlot();
      m_slots[n].sig = sig;
      m_slots[n].name = name;
      m_slots[n].version = version;
      m_slots[n].tf = tf;
      m_slots[n].magic = magic;
      m_slots[n].overnight = overnight && BG_OVERNIGHT_MAX_HOLD_MIN > 0;
      return true;
     }

#ifdef BG_HOST
   // the exchange rate behind every lot size (Risk.mqh, CanPrice): asked for at the start and every 5 s
   void              CheckPrice(void)
     {
      bool ok = m_risk.CanPrice();
      if(ok != m_price_ok)
         Print("botterter gold: the loss at a stop ", ok ? "can be priced" : "cannot be priced: no entries until it can");
      m_price_ok = ok;
     }
#endif

   int               Init(string run_id, double fixed_lots, bool probe_only, string build_hash)
     {
      m_tester = (MQLInfoInteger(MQL_TESTER) != 0);
      m_async = !m_tester;
      m_symbol = _Symbol;
      m_run_id = run_id;
      m_build_hash = build_hash;
      m_fixed_lots = m_tester ? fixed_lots : 0.0;   // fixed lots exist only in the tester
      m_probe = m_tester && probe_only;
      if(StringFind(m_symbol, "GOLD") != 0 && StringFind(m_symbol, "XAU") != 0)
        {
         PrintFormat("botterter gold: this EA trades GOLD only, not %s", m_symbol);
         return INIT_FAILED;
        }
#ifdef BOTTERTER_GOLD_REHEARSE
      m_taken = !m_tester && Taken();
#endif
      if(!CanSend() && !Idle())
        {
         Print("botterter gold: REFUSED: this account is not a DEMO account (only a live build trades real money)");
         return INIT_FAILED;
        }
      m_risk.Init(m_symbol);
#ifdef BG_HOST
      if(!m_tester)
         CheckPrice();                    // before the positions: Adopt prices their stops
#endif
      m_news.Init(m_tester);
      if(Idle())
        {
         Print("botterter gold: this REHEARSAL build does nothing on ", m_taken ? "the account of the forward demo: "
               "log in to another demo account" : "a real account");
         WriteStatus(true);
         return INIT_SUCCEEDED;               // a failed start would take the EA off its chart
        }
      m_start_balance = StartBalance();
      OpenLog();
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         CGoldSlot *s = m_slots[i];
         s.ctx.Setup(m_symbol, s.tf);
         if(!s.sig.Init(s.ctx))
           {
            PrintFormat("botterter gold: module %s failed to initialise", s.name);
            return INIT_FAILED;
           }
         s.last_bar = iTime(m_symbol, s.tf, 0);
         RestorePos(s);                   // the plan of a trade left from before a reload
         Sync(s);                         // its position is found, or logged as closed meanwhile; others are adopted
        }
      if(!m_tester && !m_probe)
        {
         LoadDay(TimeCurrent());          // a reload keeps today's losses (2026-12-22)
         m_day_reloads = 3;
#ifdef BOTTERTER_GOLD_LIVE
         LoadPeak();
         TrialLoad(TimeCurrent());
         if(FileIsExist(AcctFile("halt"), FILE_COMMON))
            m_halt = "halted before this start (halt file)";
         ReadControl();                   // a restart keeps what a human set
#endif
         CheckKill();
         WriteStatus(true);
        }
      PrintFormat("botterter gold: %d module(s), run %s, limits %s, %s", ArraySize(m_slots), m_run_id,
                  BG_LIMITS_HASH, m_tester ? "strategy tester" : "live chart");
      return INIT_SUCCEEDED;
     }

   // Reads the kill file (live builds: also the live kill file and this account's halt file); true when it was
   // just switched on. Shared by Tick and Timer.
   bool              CheckKill(void)
     {
      bool k = FileIsExist(BG_KILL_FILE, FILE_COMMON);
#ifdef BOTTERTER_GOLD_LIVE
      k = k || FileIsExist(BG_KILL_FILE_LIVE, FILE_COMMON) || FileIsExist(AcctFile("halt"), FILE_COMMON);
      // a halt of this session is lifted only by a resume (Discord / `fx gold resume`), even if its file could not be
      // written or was deleted by hand
      if(!k && m_halt != "" && !ResumeRequested())
         k = true;
#endif
      bool turned_on = k && !m_killed;
      if(turned_on)
         Print("botterter gold: KILL SWITCH on: closing every position");
      if(!k && m_killed)
        {
         Print("botterter gold: kill switch released");
         m_halt = "";
#ifdef BOTTERTER_GOLD_LIVE
         // a resume (Discord / `fx gold resume`) removed the start and peak files: measured from now on
         m_stopped = false;
         m_start_balance = StartBalance();
         LoadPeak();
         Resumed(true);                   // stamps the resume: the week and the month count from now
         m_guard_checked = 0;
         // money taken out while it was stopped is not a loss of today: the day's start is measured again on the next
         // tick (LoadDay keeps today's closed losses)
         m_day_reloads = MathMax(m_day_reloads, 1);
         m_day_reload_at = 0;
#endif
        }
      m_killed = k;
      return turned_on;
     }

   // OnTimer of the host (every 5 s on a live chart, 2026-12-20): the kill switch also works without ticks (a quiet
   // or closed market). Closing is tried once when it turns on; Tick keeps closing on every tick while it stays on.
   void              Timer(void)
     {
      if(m_tester || m_probe)
         return;
#ifdef BG_HOST
      CheckPrice();
#endif
      if(Idle())
        {
         WriteStatus(false);
         return;
        }
      if(CheckKill())
        {
         for(int i = 0; i < ArraySize(m_slots); i++)
            Sync(m_slots[i]);
         CloseAll("kill");
        }
#ifdef BOTTERTER_GOLD_LIVE
      if(ReadControl())
        {
         for(int i = 0; i < ArraySize(m_slots); i++)
            Sync(m_slots[i]);
         ControlGuard(TimeCurrent());        // tried once here (a quiet market); Tick repeats it until it is done
         for(int i = 0; i < ArraySize(m_slots); i++)
            Sync(m_slots[i]);
        }
#endif
      WriteStatus(false);
     }

   void              Tick(void)
     {
      datetime now = TimeCurrent();
      double bid = SymbolInfoDouble(m_symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(m_symbol, SYMBOL_ASK);
      if(m_tester)
         CountTick(now);
      if(m_probe || bid <= 0.0 || ask <= 0.0 || Idle())
         return;
      // kill switch (live only): close everything and trade nothing while the file exists
      if(!m_tester && now - m_kill_checked >= 5)
        {
         m_kill_checked = now;
         CheckKill();
#ifdef BOTTERTER_GOLD_LIVE
         ReadControl();                      // ControlGuard below acts on it
#endif
#ifdef BG_HOST
         CloseOrphans();
#endif
        }
      for(int i = 0; i < ArraySize(m_slots); i++)
         Sync(m_slots[i]);
      WriteStatus(false);
      if(m_killed)
        {
         CloseAll("kill");
         m_news.Refresh(now);                // else the status file calls the calendar unreadable after a long stop
         return;
        }
      if(m_stopped)
        {
         CloseAll("account_stop");           // until everything is closed (2026-12-23: it was tried once)
         return;
        }
      m_risk.SampleSpread(now, ask - bid);
      m_news.Refresh(now);
      long day = (long)now / 86400;
      if(m_day_reloads > 0 && now >= m_day_reload_at)
        {
         if(LoadDay(now))
            m_day_reloads--;
         m_day_reload_at = now + 30;
        }
      if(day != m_day)
         NewDay(day, now);
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      Funded(equity);
      if(equity < m_start_balance * BG_STOP_PCT / 100.0)
        {
#ifdef BOTTERTER_GOLD_LIVE
         Halt(StringFormat("account_stop: equity %.0f < %.0f%% of the start balance %.0f", equity, BG_STOP_PCT,
                           m_start_balance));
#else
         CloseAll("account_stop");
         m_stopped = true;
         PrintFormat("botterter gold: ACCOUNT STOP: equity %.0f < %.0f%% of %.0f; restart the EA to resume", equity,
                     BG_STOP_PCT, m_start_balance);
#endif
         return;
        }
#ifdef BOTTERTER_GOLD_LIVE
      LiveGuard(now, equity);
      if(m_killed)
         return;
      TrialGuard(now);
      ControlGuard(now);
#endif
#ifndef BOTTERTER_GOLD_FORWARD                 // the forward demo: no module stops another one (2026-12-24)
      if(!m_day_halted && equity < m_day_equity * (1.0 - BG_ACCOUNT_DAILY_LOSS_PCT / 100.0))
        {
         m_day_halted = true;
        }
      if(m_day_halted && AnyPosition())
         CloseAll("account_daily_loss");     // until everything is closed (2026-12-23: it was tried once)
#endif
      if(m_risk.MustFlat(now))
        {
         // before the daily break: every intraday module; an overnight module only on Friday evening, at the
         // weekend and on the days in early_closes (human decision 2026-12-23)
         bool all = m_risk.MustFlatOvernight(now);
         string why = m_risk.FridayFlat(now) ? "friday" : "eod";
         for(int i = 0; i < ArraySize(m_slots); i++)
            if(m_slots[i].pos_ticket != 0 && (all || !m_slots[i].overnight))
               Close(m_slots[i], why);
        }
      if(m_news.InWindow(now) && AnyPosition())   // (2026-12-24) also then: an overnight module is still open there
         CloseAll("news");
      // the modules without a position first: their entries leave at once, while a stop change or a close of the others
      // waits for the server's answer (2026-12-24; the order of one module's own steps is the same)
      for(int round = 0; round < 2; round++)
         for(int i = 0; i < ArraySize(m_slots); i++)
           {
            CGoldSlot *s = m_slots[i];
            if(round == 0)
               s.busy = (s.pos_ticket != 0 || s.awaiting);
            if(s.busy == (round == 1))
               Work(s, now, bid, ask);
           }
     }

   // OnTradeTransaction of the hosts: the server's answer to an entry that did not wait for it (SendAsync). Filled:
   // the next Sync finds the position. Refused: sent once more, waiting this time, when that can help; else the
   // module's plan is dropped and it is free again
   void              Transaction(const MqlTradeTransaction &trans, const MqlTradeRequest &request,
                                 const MqlTradeResult &result)
     {
      if(trans.type != TRADE_TRANSACTION_REQUEST)
         return;
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         CGoldSlot *s = m_slots[i];
         if(!s.awaiting || s.request_id != (long)result.request_id)
            continue;
         s.request_id = -1;
         uint code = result.retcode;
         if(code == TRADE_RETCODE_DONE || code == TRADE_RETCODE_PLACED || code == TRADE_RETCODE_DONE_PARTIAL)
            return;
         PrintFormat("botterter gold: the entry of %s: answer %d (%s)", s.name, code, result.comment);
         if(MayResend(code))
           {
            MqlTradeRequest again = request;
            MqlTradeResult res;
            if(Resend(again, res))
               return;
            code = res.retcode;
           }
         NoteClosed(code);
         m_send_failed++;
         if(MayFill(code))
            return;                           // it may still fill: the plan waits for the position (30 s)
         SkipLog(s, "order_failed", TimeCurrent());
         s.ClearTrade();
         return;
        }
     }

   double            Tester(void)
     {
      WriteTesterFiles();
      return m_net;
     }

   void              Deinit(const int reason)
     {
      for(int i = 0; i < ArraySize(m_slots) && !Idle(); i++)
         Sync(m_slots[i]);
      WriteTesterFiles();
      for(int i = 0; i < ArraySize(m_slots); i++)
        {
         if(CheckPointer(m_slots[i].sig) == POINTER_DYNAMIC)
           {
            m_slots[i].sig.Deinit();
            delete m_slots[i].sig;
           }
         delete m_slots[i];
        }
      ArrayResize(m_slots, 0);
      if(m_log != INVALID_HANDLE)
        {
         FileClose(m_log);
         m_log = INVALID_HANDLE;
        }
     }
  };

#endif
