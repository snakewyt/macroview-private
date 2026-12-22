import copy
import unittest
from datetime import datetime, date, timedelta

from scripts.fetch_macro_calendar import TZ, parse_rows, merge, clean_num, boj_rate

class CalendarRefreshTest(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,22,12,0,tzinfo=TZ)
        self.lo=self.now.date()-timedelta(days=14)
        self.hi=self.now.date()+timedelta(days=31)

    def raw(self, country, title, when, actual="", forecast="", previous="", unit="%"):
        return {"country":country,"title":title,"event":title,"public_date":int(when.timestamp()),
                "value":actual,"actual":actual,"forecast":forecast,"previous":previous,"unit":unit,
                "importance":4,"uri":"https://wallstreetcn.com/calendar/TEST/overview"}

    def test_future_forecast_and_release_are_distinct(self):
        release=datetime(2026,12,23,21,30,tzinfo=TZ)
        values=[self.raw("美国","核心PCE物价指数同比",release,"3.3","3.2","3.3")]
        first=merge({"as_of":"2026-12-11T00:00:00+08:00","events":[]},parse_rows(values,self.now,self.lo,self.hi),self.now)
        row=first["events"][0]
        self.assertNotIn("actual",row)
        self.assertIn("3.2%",row["forecast"][0]["text"])
        self.assertEqual((row["date"],row["time"]),("2026-12-23","21:30"))
        self.assertEqual(row["date_kind"],"estimated")
        later=release+timedelta(minutes=5)
        values[0]["forecast"]="9"
        done=merge(first,parse_rows(values,later,self.lo,self.hi),later)
        self.assertIn("3.3%",done["events"][0]["actual"])
        self.assertEqual(done["events"][0]["forecast"],row["forecast"])
        self.assertNotIn("comparison_evidence",done["events"][0])
        self.assertEqual(merge(done,parse_rows(values,later,self.lo,self.hi),later),done)

    def test_never_overwrite_manual_evidence_or_fill_retroactive_forecast(self):
        when=datetime(2026,12,10,21,30,tzinfo=TZ)
        original={"id":"us_cpi","date":"2026-12-10","actual":"official","date_kind":"reported","comparison_evidence":{"x":1}}
        row=self.raw("美国","11月CPI同比",when,"99","3","2")
        original_doc={"as_of":"2026-12-11T00:00:00+08:00","events":[original]}
        self.assertEqual(merge(original_doc,parse_rows([row],self.now,self.lo,self.hi),self.now),original_doc)
        retail=self.raw("美国","11月零售销售环比",datetime(2026,12,16,21,30,tzinfo=TZ),"0","1","0.2")
        result=merge({"as_of":"2026-12-11T00:00:00+08:00","events":[]},parse_rows([retail],self.now,self.lo,self.hi),self.now)
        self.assertEqual(result["events"][0]["id"],"us_retail")
        self.assertIn("0%",result["events"][0]["actual"])
        self.assertNotIn("forecast",result["events"][0])

    def test_combined_components_and_headline_vs_core(self):
        x=datetime(2027,1,12,10,0,tzinfo=TZ)
        partial=self.raw("中国","12月规模以上工业增加值同比",x,"4","","5")
        after=datetime(2027,1,13,1,0,tzinfo=TZ)
        group=parse_rows([partial],after,self.lo,self.hi)
        result=merge({"as_of":None,"events":[]},group,after)
        self.assertNotIn("actual",result["events"][0])
        core=self.raw("美国","零售销售(除汽车)环比",self.now,"8")
        self.assertFalse(parse_rows([core],self.now,self.lo,self.hi))

    def test_unsafe_value_and_boj(self):
        self.assertEqual(clean_num("","%"),"")
        self.assertEqual(clean_num("0","%"),"0%")
        self.assertEqual(clean_num("nan","%"),"")
        s="The Bank will encourage the uncollateralized overnight call rate to remain at around 1.5 percent."
        self.assertEqual(boj_rate(s),"1.5")
        self.assertIsNone(boj_rate("inflation stands at around 2 percent."))

    def test_official_backfill(self):
        r={"id":"jp_boj","date":"2026-12-18","date_kind":"official","sources":[]}
        result=merge({"as_of":None,"events":[r]}, {},self.now)
        self.assertIn("1.50%",result["events"][0]["actual"])
        self.assertEqual(result["events"][0]["date_kind"],"reported")
