//+------------------------------------------------------------------+
//| News.mqh  (botterter GOLD EA lane, human-owned)                  |
//|                                                                  |
//| USD releases of importance >= BG_NEWS_MIN_IMPORTANCE: no new     |
//| trade from BG_NEWS_BEFORE_MIN before to BG_NEWS_AFTER_MIN after  |
//| a release, and open positions are closed inside the window.      |
//| (human decision 2026-12-22) The major releases, whose event code |
//| starts with one of BG_NEWS_MAJOR_CODES (payrolls, CPI, the Fed's |
//| rate decision, the FOMC press conference), get the wider window  |
//| BG_NEWS_MAJOR_BEFORE_MIN .. BG_NEWS_MAJOR_AFTER_MIN.             |
//| (human decision 2026-12-24) Releases whose event code starts     |
//| with one of BG_NEWS_EXTRA_CODES count whatever their importance  |
//| (the FOMC minutes are only 2 in the calendar), with the normal   |
//| window.                                                          |
//|                                                                  |
//| Strategy tester: MQL5's Calendar functions do not work there, so |
//| the releases come from Common\Files\botterter_gold_news.tsv,     |
//| written by botterter before every run (fx/gold/tester.py) from   |
//| the calendar history with each release's own server time        |
//| (columns: time_server, currency, importance[, event_code]).      |
//| Live: CalendarValueHistory every 10 minutes (works on a VPS too).|
//| (2026-12-22) On a chart, a calendar that could not be read for   |
//| BG_NEWS_CALENDAR_STALE_MIN blocks new entries (Blocked()): the   |
//| rule fails closed. A failed or empty reload keeps what it had.   |
//+------------------------------------------------------------------+
#ifndef BOTTERTER_GOLD_NEWS_MQH
#define BOTTERTER_GOLD_NEWS_MQH

#define BG_NEWS_FILE "botterter_gold_news.tsv"

class CGoldNews
  {
private:
   datetime          m_times[];       // release times (server clock), ascending
   bool              m_major[];       // the wide window applies
   string            m_codes[];       // prefixes of the major event codes
   string            m_extra[];       // prefixes of the codes that count at any importance
   bool              m_tester;
   bool              m_ok;            // the last read worked (tester: the file was read)
   datetime          m_loaded;        // the last read attempt (chart)
   datetime          m_loaded_ok;     // the last read that worked (chart)
   int               m_cursor;

   int               BeforeS(bool major)
     {
      return 60 * (major ? MathMax(BG_NEWS_MAJOR_BEFORE_MIN, BG_NEWS_BEFORE_MIN) : BG_NEWS_BEFORE_MIN);
     }
   int               AfterS(bool major)
     {
      return 60 * (major ? MathMax(BG_NEWS_MAJOR_AFTER_MIN, BG_NEWS_AFTER_MIN) : BG_NEWS_AFTER_MIN);
     }

   bool              Starts(string code, string &prefixes[])
     {
      if(code == "")
         return false;
      for(int i = 0; i < ArraySize(prefixes); i++)
         if(prefixes[i] != "" && StringFind(code, prefixes[i]) == 0)
            return true;
      return false;
     }
   bool              Major(string code) { return Starts(code, m_codes); }

   // a release that opens a window
   bool              Relevant(int importance, string code)
     {
      return importance >= BG_NEWS_MIN_IMPORTANCE || Starts(code, m_extra);
     }

   // inserted in time order (the file and the calendar come almost sorted: cheap)
   void              Add(datetime t, bool major, datetime &times[], bool &majors[])
     {
      int n = ArraySize(times);
      ArrayResize(times, n + 1, 1024);
      ArrayResize(majors, n + 1, 1024);
      int i = n;
      while(i > 0 && times[i - 1] > t)
        {
         times[i] = times[i - 1];
         majors[i] = majors[i - 1];
         i--;
        }
      times[i] = t;
      majors[i] = major;
     }

   void              Adopt(datetime &times[], bool &majors[])
     {
      int n = ArraySize(times);
      ArrayResize(m_times, n);
      ArrayResize(m_major, n);
      for(int i = 0; i < n; i++)
        {
         m_times[i] = times[i];
         m_major[i] = majors[i];
        }
      m_cursor = 0;
     }

   bool              LoadFile(void)
     {
      datetime times[];
      bool majors[];
      int h = FileOpen(BG_NEWS_FILE, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t', CP_UTF8);
      if(h == INVALID_HANDLE)
        {
         PrintFormat("botterter gold: %s not found in Common\\Files (%d): the release rule is OFF", BG_NEWS_FILE,
                     GetLastError());
         return false;
        }
      bool header = true;
      while(!FileIsEnding(h))
        {
         string line = FileReadString(h);
         if(header)
           {
            header = false;
            continue;
           }
         string parts[];
         int k = StringSplit(line, '\t', parts);
         if(k < 3)
            continue;
         if(parts[1] != "USD")
            continue;
         string code = (k >= 4) ? parts[3] : "";
         if(!Relevant((int)StringToInteger(parts[2]), code))
            continue;
         Add((datetime)StringToInteger(parts[0]), Major(code), times, majors);
        }
      FileClose(h);
      Adopt(times, majors);
      return ArraySize(m_times) > 0;
     }

   bool              LoadLive(datetime now)
     {
      MqlCalendarValue values[];
      if(!CalendarValueHistory(values, now - 86400, now + 7 * 86400, NULL, "USD"))
        {
         PrintFormat("botterter gold: CalendarValueHistory failed (%d): the releases read before are kept",
                     GetLastError());
         return false;
        }
      datetime times[];
      bool majors[];
      int n = ArraySize(values);
      if(n == 0)                       // eight days without one USD release: the calendar is not there (2026-12-23)
        {
         Print("botterter gold: the calendar holds no USD release: the releases read before are kept");
         return false;
        }
      for(int i = 0; i < n; i++)
        {
         MqlCalendarEvent ev;
         if(!CalendarEventById(values[i].event_id, ev))
           {
            PrintFormat("botterter gold: calendar event %I64u not read (%d): the releases read before are kept",
                        values[i].event_id, GetLastError());
            return false;
           }
         if(!Relevant((int)ev.importance, ev.event_code) || (int)ev.time_mode != 0)
            continue;
         Add(values[i].time, Major(ev.event_code), times, majors);
        }
      Adopt(times, majors);
      return true;
     }

public:
                     CGoldNews(void)
     {
      m_tester = false;
      m_ok = false;
      m_loaded = 0;
      m_loaded_ok = 0;
      m_cursor = 0;
     }

   void              Init(bool tester)
     {
      m_tester = tester;
      m_cursor = 0;
      StringSplit(BG_NEWS_MAJOR_CODES, ',', m_codes);
      StringSplit(BG_NEWS_EXTRA_CODES, ',', m_extra);
      if(m_tester)
         m_ok = LoadFile();
     }

   bool              Ok(void)    { return m_ok; }
   int               Count(void) { return ArraySize(m_times); }

   // call every tick; reloads the live calendar every 10 minutes
   void              Refresh(datetime now)
     {
      if(m_tester)
         return;
      if(now - m_loaded >= 600 || m_loaded == 0)
        {
         m_ok = LoadLive(now);
         m_loaded = now;
         if(m_ok)
            m_loaded_ok = now;
        }
     }

   // chart only: true while no calendar read has worked for BG_NEWS_CALENDAR_STALE_MIN (no new entries then)
   bool              Blocked(datetime now)
     {
      if(m_tester)
         return false;
      return m_loaded_ok == 0 || now - m_loaded_ok > BG_NEWS_CALENDAR_STALE_MIN * 60;
     }

   // true while `now` is inside a release window
   bool              InWindow(datetime now)
     {
      int n = ArraySize(m_times);
      if(n == 0)
         return false;
      // the release at the cursor ended its window before now: skipped for good (time only moves forward)
      while(m_cursor < n && m_times[m_cursor] + AfterS(m_major[m_cursor]) < now)
         m_cursor++;
      int max_before = BeforeS(true);
      for(int i = m_cursor; i < n; i++)
        {
         if(m_times[i] - max_before > now)
            return false;
         if(now >= m_times[i] - BeforeS(m_major[i]) && now <= m_times[i] + AfterS(m_major[i]))
            return true;
        }
      return false;
     }

   // the next window that has not ended yet (the status file): its start, end and whether it is major
   bool              NextWindow(datetime now, datetime &from, datetime &to, bool &major)
     {
      int n = ArraySize(m_times);
      for(int i = 0; i < n; i++)
        {
         if(m_times[i] + AfterS(m_major[i]) < now)
            continue;
         from = m_times[i] - BeforeS(m_major[i]);
         to = m_times[i] + AfterS(m_major[i]);
         major = m_major[i];
         return true;
        }
      return false;
     }
  };

#endif
