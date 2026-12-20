//+------------------------------------------------------------------+
//| News.mqh  (botterter GOLD EA lane, human-owned)                  |
//|                                                                  |
//| USD releases of importance >= BG_NEWS_MIN_IMPORTANCE: no new     |
//| trade from BG_NEWS_BEFORE_MIN before to BG_NEWS_AFTER_MIN after  |
//| a release, and open positions are closed inside the window.      |
//|                                                                  |
//| Strategy tester: MQL5's Calendar functions do not work there, so |
//| the releases come from Common\Files\botterter_gold_news.tsv,     |
//| written by botterter before every run (fx/gold/tester.py) from   |
//| the calendar history with each release's own server time        |
//| (columns: time_server, currency, importance).                    |
//| Live: CalendarValueHistory every 10 minutes (works on a VPS too).|
//+------------------------------------------------------------------+
#ifndef BOTTERTER_GOLD_NEWS_MQH
#define BOTTERTER_GOLD_NEWS_MQH

#define BG_NEWS_FILE "botterter_gold_news.tsv"

class CGoldNews
  {
private:
   datetime          m_times[];       // release times (server clock), ascending
   bool              m_tester;
   bool              m_ok;            // a calendar was read (else the window rule is off and the log says so)
   datetime          m_loaded;
   int               m_cursor;

   void              Add(datetime t)
     {
      int n = ArraySize(m_times);
      ArrayResize(m_times, n + 1, 1024);
      m_times[n] = t;
     }

   bool              LoadFile(void)
     {
      ArrayResize(m_times, 0);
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
         if(StringSplit(line, '\t', parts) < 3)
            continue;
         if(parts[1] != "USD")
            continue;
         if((int)StringToInteger(parts[2]) < BG_NEWS_MIN_IMPORTANCE)
            continue;
         Add((datetime)StringToInteger(parts[0]));
        }
      FileClose(h);
      ArraySort(m_times);
      return ArraySize(m_times) > 0;
     }

   bool              LoadLive(datetime now)
     {
      MqlCalendarValue values[];
      if(!CalendarValueHistory(values, now - 86400, now + 7 * 86400, NULL, "USD"))
        {
         PrintFormat("botterter gold: CalendarValueHistory failed (%d): the release rule is OFF", GetLastError());
         return false;
        }
      ArrayResize(m_times, 0);
      int n = ArraySize(values);
      for(int i = 0; i < n; i++)
        {
         MqlCalendarEvent ev;
         if(!CalendarEventById(values[i].event_id, ev))
            continue;
         if((int)ev.importance < BG_NEWS_MIN_IMPORTANCE || (int)ev.time_mode != 0)
            continue;
         Add(values[i].time);
        }
      ArraySort(m_times);
      return true;
     }

public:
                     CGoldNews(void)
     {
      m_tester = false;
      m_ok = false;
      m_loaded = 0;
      m_cursor = 0;
     }

   void              Init(bool tester)
     {
      m_tester = tester;
      m_cursor = 0;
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
         m_cursor = 0;
        }
     }

   // true while `now` is inside a release window
   bool              InWindow(datetime now)
     {
      int n = ArraySize(m_times);
      if(n == 0)
         return false;
      int before = BG_NEWS_BEFORE_MIN * 60;
      int after = BG_NEWS_AFTER_MIN * 60;
      // releases that ended their window before now are skipped for good (time only moves forward)
      while(m_cursor < n && m_times[m_cursor] + after < now)
         m_cursor++;
      for(int i = m_cursor; i < n; i++)
        {
         if(m_times[i] - before > now)
            return false;
         if(now >= m_times[i] - before && now <= m_times[i] + after)
            return true;
        }
      return false;
     }
  };

#endif
