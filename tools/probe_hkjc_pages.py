from datetime import date
import httpx
from selectolax.parser import HTMLParser
day=date(2026,12,29)
base="https://racing.hkjc.com/en-us/local/information"
with httpx.Client(follow_redirects=True,timeout=25,headers={"user-agent":"Mozilla/5.0"}) as c:
 for kind,params in [
  ("entries",{"racedate":day.strftime("%Y/%m/%d"),"Racecourse":"HV","View":"All"}),
  ("racecard",{"racedate":day.strftime("%Y/%m/%d"),"Racecourse":"HV","RaceNo":1}),
 ]:
  r=c.get(f"{base}/{kind}",params=params)
  tree=HTMLParser(r.text)
  print("\nPAGE",kind,r.status_code,len(r.content),"URL",r.url,flush=True)
  txt=" ".join(tree.root.text(separator=" ").split())
  print("TEXT",txt[:1150],flush=True)
  print("TITLE",[(e.text(strip=True))[:120] for e in tree.css("title")][:2],flush=True)
  for n,t in enumerate(tree.css("table")[:18]):
   rows=t.css("tr")
   print("TABLE",n,"cls",t.attributes.get("class"),"id",t.attributes.get("id"),"rows",len(rows),"head",[" ".join(x.text(separator=" ").split())[:220] for x in rows[:3]],flush=True)
  print("HORSE ROW LINK", [[(a.attributes.get("href"),a.text(strip=True)) for a in row.css("a[href]")] for t in tree.css("table.loc")[:1] for row in t.css("tr")[1:4]],flush=True)
  print("CONTEXT",[(t.tag,t.attributes.get("class"),t.attributes.get("id"),t.text(strip=True)[:150]) for t in tree.css("div") if "meeting" in (t.attributes.get("class") or "").lower()][:6],flush=True)
  print("LINKS",[(a.attributes.get("href"),a.text(strip=True)[:55]) for a in tree.css("a[href]") if "horse" in (a.attributes.get("href") or "").lower()][:8],flush=True)
