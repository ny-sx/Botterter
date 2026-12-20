//+------------------------------------------------------------------+
//| GoldImportTicks.mq5  (botterter GOLD EA lane, human-owned)       |
//|                                                                  |
//| Plan 1 (human decision 2026-12-20): Dukascopy XAUUSD real ticks   |
//| into a custom symbol of the TESTER terminal, so MT5's tester can |
//| replay them. botterter (fx/gold/history.py) writes the day files |
//| and a manifest to Common\Files\botterter_gold\import\ and starts |
//| the tester terminal with this script in [StartUp]. The script    |
//| creates the custom symbol from the broker's GOLD symbol (contract|
//| size, tick value, margin, sessions are copied), replaces each    |
//| day's ticks and M1 bars, writes a result file and closes the     |
//| terminal. It never trades.                                       |
//|                                                                  |
//| Manifest (tab-separated, ASCII):                                 |
//|   SYMBOL <custom name> <origin symbol>                           |
//|   DAY <file> <first time_msc> <last time_msc> <ticks>            |
//| Day file (little-endian): int n, long time_msc[n], double bid[n],|
//|   double ask[n], int m, long bar_time[m] (s), double open[m],    |
//|   high[m], low[m], close[m], long tick_volume[m], int spread[m]  |
//| Result: OK <file> <ticks> <bars> | ERROR <text> ..., then END.    |
//+------------------------------------------------------------------+
#property script_show_inputs false
#property strict

input string Manifest = "";

#define BG_IMPORT_DIR "botterter_gold\\import\\"

int g_out = INVALID_HANDLE;

void Out(string line)
  {
   if(g_out != INVALID_HANDLE)
     {
      FileWriteString(g_out, line + "\r\n");
      FileFlush(g_out);
     }
   Print("botterter gold import: ", line);
  }

bool EnsureSymbol(string name, string origin)
  {
   bool is_custom = false;
   if(SymbolExist(name, is_custom))
     {
      if(!is_custom)
        {
         Out("ERROR\tthe broker has a symbol named " + name + ": choose another gold.history.custom_symbol");
         return false;
        }
     }
   else
     {
      ResetLastError();
      if(!CustomSymbolCreate(name, "Botterter", origin))
        {
         Out("ERROR\tCustomSymbolCreate " + name + " from " + origin + " failed: " + IntegerToString(GetLastError()));
         return false;
        }
     }
   SymbolSelect(name, true);
   return true;
  }

bool ImportDay(string name, string file, long first_msc, long last_msc)
  {
   int h = FileOpen(BG_IMPORT_DIR + file, FILE_READ | FILE_BIN | FILE_COMMON);
   if(h == INVALID_HANDLE)
     {
      Out("ERROR\t" + file + "\tcannot open: " + IntegerToString(GetLastError()));
      return false;
     }
   int n = FileReadInteger(h, INT_VALUE);
   long tm[];
   double bid[], ask[];
   if(n <= 0 || ArrayResize(tm, n) != n || ArrayResize(bid, n) != n || ArrayResize(ask, n) != n
      || FileReadArray(h, tm, 0, n) != (uint)n || FileReadArray(h, bid, 0, n) != (uint)n
      || FileReadArray(h, ask, 0, n) != (uint)n)
     {
      FileClose(h);
      Out("ERROR\t" + file + "\tbad tick block (n=" + IntegerToString(n) + ")");
      return false;
     }
   int m = FileReadInteger(h, INT_VALUE);
   long bt[], tv[];
   double o[], hi[], lo[], c[];
   int sp[];
   if(m < 0 || ArrayResize(bt, m) != m || ArrayResize(tv, m) != m || ArrayResize(o, m) != m
      || ArrayResize(hi, m) != m || ArrayResize(lo, m) != m || ArrayResize(c, m) != m || ArrayResize(sp, m) != m
      || (m > 0 && (FileReadArray(h, bt, 0, m) != (uint)m || FileReadArray(h, o, 0, m) != (uint)m
                    || FileReadArray(h, hi, 0, m) != (uint)m || FileReadArray(h, lo, 0, m) != (uint)m
                    || FileReadArray(h, c, 0, m) != (uint)m || FileReadArray(h, tv, 0, m) != (uint)m
                    || FileReadArray(h, sp, 0, m) != (uint)m)))
     {
      FileClose(h);
      Out("ERROR\t" + file + "\tbad bar block (m=" + IntegerToString(m) + ")");
      return false;
     }
   FileClose(h);

   MqlTick ticks[];
   ArrayResize(ticks, n);
   for(int i = 0; i < n; i++)
     {
      ZeroMemory(ticks[i]);
      ticks[i].time = (datetime)(tm[i] / 1000);
      ticks[i].time_msc = tm[i];
      ticks[i].bid = bid[i];
      ticks[i].ask = ask[i];
      ticks[i].flags = TICK_FLAG_BID | TICK_FLAG_ASK;
     }
   ResetLastError();
   int added = CustomTicksReplace(name, first_msc, last_msc, ticks);
   if(added < 0)
     {
      Out("ERROR\t" + file + "\tCustomTicksReplace failed: " + IntegerToString(GetLastError()));
      return false;
     }
   int bars = 0;
   if(m > 0)
     {
      MqlRates rates[];
      ArrayResize(rates, m);
      for(int j = 0; j < m; j++)
        {
         ZeroMemory(rates[j]);
         rates[j].time = (datetime)bt[j];
         rates[j].open = o[j];
         rates[j].high = hi[j];
         rates[j].low = lo[j];
         rates[j].close = c[j];
         rates[j].tick_volume = tv[j];
         rates[j].spread = sp[j];
        }
      ResetLastError();
      bars = CustomRatesReplace(name, (datetime)bt[0], (datetime)bt[m - 1], rates);
      if(bars < 0)
        {
         Out("ERROR\t" + file + "\tCustomRatesReplace failed: " + IntegerToString(GetLastError()));
         return false;
        }
     }
   Out("OK\t" + file + "\t" + IntegerToString(added) + "\t" + IntegerToString(bars));
   return true;
  }

void OnStart()
  {
   string base = Manifest;
   StringReplace(base, ".txt", "");
   g_out = FileOpen(BG_IMPORT_DIR + base + ".result.txt", FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   int mh = FileOpen(BG_IMPORT_DIR + Manifest, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(mh == INVALID_HANDLE)
      Out("ERROR\tcannot open the manifest " + Manifest + ": " + IntegerToString(GetLastError()));
   else
     {
      string name = "";
      bool ok = true;
      while(!FileIsEnding(mh) && ok && !IsStopped())
        {
         string line = FileReadString(mh);
         string f[];
         if(StringSplit(line, '\t', f) < 1)
            continue;
         if(f[0] == "SYMBOL" && ArraySize(f) >= 3)
           {
            name = f[1];
            ok = EnsureSymbol(name, f[2]);
           }
         else
            if(f[0] == "DAY" && ArraySize(f) >= 4)
              {
               if(name == "")
                 {
                  Out("ERROR\tDAY before SYMBOL");
                  ok = false;
                 }
               else
                  ImportDay(name, f[1], StringToInteger(f[2]), StringToInteger(f[3]));
              }
        }
      FileClose(mh);
     }
   Out("END");
   if(g_out != INVALID_HANDLE)
      FileClose(g_out);
   TerminalClose(0);
  }
//+------------------------------------------------------------------+
