//+------------------------------------------------------------------+
//| BotterterCalendar.mq5                                            |
//| botterter (wiki/markets/mt5.md, "Economic calendar")              |
//|                                                                  |
//| A SERVICE that writes MetaTrader 5's built-in economic calendar  |
//| to text files for the Python side, because the MetaTrader5       |
//| Python package has no calendar functions. It only reads the      |
//| calendar: it never trades and never opens a chart.               |
//|                                                                  |
//| Files (the terminal's MQL5\Files folder; tab separated, UTF-8):  |
//|   botterter_calendar.tsv          LookBackDays .. LookAheadDays, |
//|                                   rewritten every EverySeconds   |
//|   botterter_calendar_history.tsv  HistoryFromYear .. now, once a |
//|                                   day, importance >= the minimum |
//| Times are the trade server's clock (Python converts them to UTC  |
//| with config/fx.yaml server_time). Values are the calendar's raw  |
//| integers (value x 10^6); an empty field = no value.              |
//|                                                                  |
//| Install (human, once per terminal): copy this file to            |
//| <terminal>\MQL5\Services\, open it in MetaEditor (F4), Compile   |
//| (F7); in the terminal's Navigator > Services, right-click        |
//| BotterterCalendar > Add service > OK. It restarts with the       |
//| terminal.                                                        |
//+------------------------------------------------------------------+
#property service
#property copyright "botterter"
#property version   "1.01"

input int LookBackDays          = 3;
input int LookAheadDays         = 14;
input int EverySeconds          = 600;
input int HistoryFromYear       = 2015;
input int HistoryMinImportance  = 2;     // 1 low, 2 moderate, 3 high

string Clean(string s)
  {
   StringReplace(s, "\t", " ");
   StringReplace(s, "\r", " ");
   StringReplace(s, "\n", " ");
   return s;
  }

string Num(const long v)
  {
   if(v == LONG_MIN)
      return "";
   return IntegerToString(v);
  }

bool Export(const string file, const datetime from, const datetime to, const int min_importance)
  {
   MqlCalendarValue values[];
   ResetLastError();
   if(!CalendarValueHistory(values, from, to))
     {
      PrintFormat("botterter calendar: CalendarValueHistory failed (%d)", GetLastError());
      return false;
     }
   string tmp = file + ".tmp";
   int h = FileOpen(tmp, FILE_WRITE | FILE_TXT | FILE_ANSI, '\t', CP_UTF8);
   if(h == INVALID_HANDLE)
     {
      PrintFormat("botterter calendar: cannot open %s (%d)", tmp, GetLastError());
      return false;
     }
   FileWriteString(h, "value_id\tevent_id\ttime_server\ttime_mode\tcurrency\tcountry\timportance\tsector\t"
                      "event_code\tname\tactual\tforecast\tprev\trevised_prev\tunit\tmultiplier\n");
   int n = ArraySize(values);
   int written = 0;
   for(int i = 0; i < n; i++)
     {
      MqlCalendarEvent ev;
      if(!CalendarEventById(values[i].event_id, ev))
         continue;
      if((int)ev.importance < min_importance)
         continue;
      MqlCalendarCountry c;
      if(!CalendarCountryById(ev.country_id, c))
         continue;
      string line = IntegerToString((long)values[i].id) + "\t" + IntegerToString((long)values[i].event_id) + "\t" +
                    IntegerToString((long)values[i].time) + "\t" + IntegerToString((int)ev.time_mode) + "\t" +
                    Clean(c.currency) + "\t" + Clean(c.code) + "\t" + IntegerToString((int)ev.importance) + "\t" +
                    IntegerToString((int)ev.sector) + "\t" + Clean(ev.event_code) + "\t" + Clean(ev.name) + "\t" +
                    Num(values[i].actual_value) + "\t" + Num(values[i].forecast_value) + "\t" +
                    Num(values[i].prev_value) + "\t" + Num(values[i].revised_prev_value) + "\t" +
                    IntegerToString((int)ev.unit) + "\t" + IntegerToString((int)ev.multiplier) + "\n";
      FileWriteString(h, line);
      written++;
     }
   FileClose(h);
   if(!FileMove(tmp, 0, file, FILE_REWRITE))
     {
      PrintFormat("botterter calendar: cannot replace %s (%d)", file, GetLastError());
      return false;
     }
   return true;
  }

// the trade server's offset is known only once the terminal is connected: a file exported before that is in UTC (found
// 2026-12-23, 3 s after a start). XM's servers run at UTC+2 / UTC+3
bool ClockReady(void)
  {
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
      return false;
   long off = (long)MathRound((double)((long)TimeTradeServer() - (long)TimeGMT()) / 3600.0);
   return off == 2 || off == 3;
  }

void OnStart()
  {
   long history_day = -1;
   while(!IsStopped())
     {
      if(!ClockReady())
        {
         Sleep(5000);
         continue;
        }
      datetime now = TimeTradeServer();
      Export("botterter_calendar.tsv", now - LookBackDays * 86400, now + LookAheadDays * 86400, 1);
      long day = (long)now / 86400;
      if(day != history_day)
        {
         datetime from = StringToTime(IntegerToString(HistoryFromYear) + ".01.01 00:00");
         if(Export("botterter_calendar_history.tsv", from, now, HistoryMinImportance))
            history_day = day;
        }
      for(int s = 0; s < EverySeconds && !IsStopped(); s++)
         Sleep(1000);
     }
  }
//+------------------------------------------------------------------+
