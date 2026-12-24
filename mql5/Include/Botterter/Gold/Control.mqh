//+------------------------------------------------------------------+
//| Control.mqh  (botterter GOLD EA lane, human-owned)               |
//|                                                                  |
//| (human decision 2026-12-24) What a human operates from Discord   |
//| on the real account while the PC is out of reach, besides the    |
//| kill switch. Only live builds read it, every 5 s, with or        |
//| without ticks. botterter (fx/gold/control.py) replaces           |
//| Common\Files\botterter_gold\control_live.txt as a whole:         |
//|                                                                  |
//|   id=<number>         a new one with every change; the host      |
//|                       answers control=<id> in its status file    |
//|   pause=1             no new trade; open positions stay          |
//|   window=<from>-<to>  server time in seconds, one line each:     |
//|                       everything closed and no new trade inside  |
//|   stop=<magic>        one line each: this module is closed and   |
//|                       takes no new trade                         |
//|   end=1               a file without it is still being written   |
//|                                                                  |
//| Lines it does not know are skipped (meta= is botterter's own).   |
//| A file that is missing, incomplete or cannot be read keeps what  |
//| was read before: only a complete file changes something.         |
//+------------------------------------------------------------------+
#ifndef BOTTERTER_GOLD_CONTROL_MQH
#define BOTTERTER_GOLD_CONTROL_MQH

#define BG_CONTROL_FILE "botterter_gold\\control_live.txt"

class CGoldControl
  {
private:
   long              m_id;            // of the file in force, 0 = none read yet
   bool              m_pause;
   datetime          m_from[];
   datetime          m_to[];
   long              m_stop[];

public:
                     CGoldControl(void)
     {
      m_id = 0;
      m_pause = false;
     }

   // true when a new complete file was read
   bool              Load(void)
     {
      if(!FileIsExist(BG_CONTROL_FILE, FILE_COMMON))
         return false;
      int h = FileOpen(BG_CONTROL_FILE, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON | FILE_SHARE_READ, '\t',
                       CP_UTF8);
      if(h == INVALID_HANDLE)
         return false;                // being replaced now: read again in 5 s
      long id = 0;
      bool pause = false, complete = false;
      datetime from[], to[];
      long stop[];
      while(!FileIsEnding(h))
        {
         string line = FileReadString(h);
         int eq = StringFind(line, "=");
         if(eq <= 0)
            continue;
         string key = StringSubstr(line, 0, eq);
         string value = StringSubstr(line, eq + 1);
         StringTrimRight(value);
         if(key == "id")
            id = StringToInteger(value);
         if(key == "pause")
            pause = (value == "1");
         if(key == "end")
            complete = (value == "1");
         if(key == "stop")
           {
            int n = ArraySize(stop);
            ArrayResize(stop, n + 1);
            stop[n] = StringToInteger(value);
           }
         if(key == "window")
           {
            string ft[];
            if(StringSplit(value, '-', ft) != 2)
               continue;
            int n = ArraySize(from);
            ArrayResize(from, n + 1);
            ArrayResize(to, n + 1);
            from[n] = (datetime)StringToInteger(ft[0]);
            to[n] = (datetime)StringToInteger(ft[1]);
           }
        }
      FileClose(h);
      if(!complete || id <= 0 || id == m_id)
         return false;
      m_id = id;
      m_pause = pause;
      ArrayFree(m_from);
      ArrayFree(m_to);
      ArrayFree(m_stop);
      ArrayCopy(m_from, from);
      ArrayCopy(m_to, to);
      ArrayCopy(m_stop, stop);
      return true;
     }

   long              Id(void)     { return m_id; }
   bool              Paused(void) { return m_pause; }

   bool              InWindow(datetime now)
     {
      for(int i = 0; i < ArraySize(m_from); i++)
         if(now >= m_from[i] && now < m_to[i])
            return true;
      return false;
     }

   bool              Stopped(long magic)
     {
      for(int i = 0; i < ArraySize(m_stop); i++)
         if(m_stop[i] == magic)
            return true;
      return false;
     }

   // why this module may not enter now ("" = it may): the reason in the skip log
   string            Holds(long magic, datetime now)
     {
      if(Stopped(magic))
         return "removed";
      if(InWindow(now))
         return "manual_window";
      return m_pause ? "paused" : "";
     }

   string            Text(datetime now)
     {
      string stops = "";
      for(int i = 0; i < ArraySize(m_stop); i++)
         stops += (i > 0 ? ";" : "") + IntegerToString(m_stop[i]);
      return "control=" + IntegerToString(m_id) + "\n" +
             "paused=" + (m_pause ? "1" : "0") + "\n" +
             "manual_window=" + (InWindow(now) ? "1" : "0") + "\n" +
             "windows=" + IntegerToString(ArraySize(m_from)) + "\n" +
             "removed=" + stops + "\n";
     }
  };

#endif
