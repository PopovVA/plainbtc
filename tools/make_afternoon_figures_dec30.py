"""Mid-article figures for the Dec. 30, 2026 afternoon articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys
from make_evening_figures_dec28 import txt, footer, SERIF

ROOT = Path(__file__).resolve().parents[1]
T = "new-york-dfs-adopts-stablecoin-rules-genius-act-jan-18-2027-dec-2026"
K = "coinbase-report-confirms-87-5-million-christmas-loss-new-solana-safeguards-dec-2026"

def ny_timeline():
    bg=(243,235,249); ink=(65,31,83); purple=(123,65,153); orange=(206,105,57); white=(255,252,246)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"New York's stablecoin rules: key dates",44,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,99),"From the state's first guidance to the new regulation",24,fill=ink)
    rows=[
      ("June 2022","First New York guidance","DFS issues its initial guidance for dollar-backed stablecoins.",purple),
      ("Dec. 30, 2026","New regulation adopted","DFS announces rules aligned with the federal GENIUS Act.",purple),
      ("Jan. 13, 2027","Publication in the State Register","The adopted regulation is scheduled to appear in the New York State Register.",orange),
      ("Jan. 18, 2027","State and federal rules take effect","The new coin-listing guidance also replaces the previous guidance.",orange),
    ]
    d.line([(316,153),(316,510)],fill=(201,177,216),width=5)
    for i,(date,title,desc,col) in enumerate(rows):
        y=137+i*107
        txt(d,(280,y+45),date,25,True,ink,anchor="rm",width=225)
        d.ellipse([303,y+32,329,y+58],fill=col)
        d.rounded_rectangle([350,y,1145,y+91],radius=15,fill=white)
        txt(d,(376,y+12),title,27,True,col,width=745)
        txt(d,(376,y+51),desc,21,fill=ink,width=745)
    footer(d,"Sources: New York Department of Financial Services, Dec. 30, 2026.",ink)
    return im

def ny_deadlines():
    bg=(232,242,232); ink=(27,76,61); green=(36,124,96); dark=(27,76,61); white=(255,254,247); orange=(190,99,48)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Deadlines in New York's new stablecoin framework",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,97),"Business days specified by the regulator",24,fill=ink)
    rows=[
      ("Timely redemption after a request: no more than",2,green),
      ("Advance notice before listing a coin: at least",10,green),
      ("Reserve shortfall leading to liquidation and redemption",15,orange),
    ]
    for i,(label,val,col) in enumerate(rows):
        y=155+i*115
        txt(d,(58,y),label,24,True,ink)
        w=900*val/15
        d.rounded_rectangle([58,y+37,58+w,y+83],radius=9,fill=col)
        txt(d,(76+w,y+60),str(val),30,True,ink,anchor="lm")
    txt(d,(58,510),"The superintendent may extend the 15-business-day period for a reserve shortfall.",22,fill=ink,width=1080)
    footer(d,"Sources: New York DFS, 23 NYCRR Part 202 and Dec. 30, 2026 coin-listing guidance.",ink)
    return im

def cb_amounts():
    bg=(255,241,230); ink=(92,34,36); red=(190,70,55); teal=(20,126,116); gold=(210,145,52)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"Coinbase's Christmas Day incident, in dollars",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,97),"Amounts reported by Coinbase for Dec. 25, 2026",24,fill=ink)
    rows=[
      ("Corporate funds withdrawn (estimated)",87.5,"$87.5 million",red),
      ("Fraudulent deposits prevented from being credited (42)",16.2,"$16.2 million",teal),
      ("Fraudulent credits reversed before withdrawal (approximately)",11,"$11 million",gold),
    ]
    for i,(label,val,display,col) in enumerate(rows):
        y=151+i*126
        txt(d,(58,y),label,24,True,ink)
        w=780*val/87.5
        d.rounded_rectangle([58,y+39,58+w,y+91],radius=9,fill=col)
        txt(d,(76+w,y+65),display,29,True,ink,anchor="lm")
    txt(d,(58,530),"Coinbase says no customer funds or accounts were affected.",23,True,ink,width=1080)
    footer(d,"Source: Coinbase incident report, Dec. 29, 2026.",ink)
    return im

def cb_timeline():
    bg=(225,243,237); ink=(18,76,72); teal=(20,126,116); red=(190,70,55); white=(255,254,247)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,35),"How Coinbase detected and stopped the exploit",42,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,97),"Dec. 25, 2026. Times are US Eastern Time.",24,fill=ink)
    events=[
      ("2:45 a.m.","First false deposits credited",red),
      ("2:53 a.m.","Monitoring detects a discrepancy",red),
      ("3:05 a.m.","Engineers open an incident",red),
      ("3:16 a.m.","Coinbase begins pausing Solana processing",teal),
      ("3:19 a.m.","Last false deposit credited",teal),
      ("4:09 a.m.","Fix goes live",teal),
    ]
    d.line([(285,150),(285,525)],fill=(164,207,194),width=5)
    for i,(time,desc,col) in enumerate(events):
        y=150+i*75
        txt(d,(245,y),time,27,True,ink,anchor="rm")
        d.ellipse([274,y-11,296,y+11],fill=col)
        d.rounded_rectangle([325,y-30,1145,y+30],radius=12,fill=white)
        txt(d,(350,y),desc,25,fill=ink,anchor="lm",width=770)
    footer(d,"Source: Coinbase incident report, Dec. 29, 2026.",ink)
    return im

FIGS={
T:[
 ("ny_timeline_dec30","timeline-new-york-stablecoin-rules-dec30-2026.webp",ny_timeline,
  "Timeline of New York stablecoin rules from June 2022 guidance to the Dec. 30, 2026 adoption, Jan. 13, 2027 publication and Jan. 18, 2027 effective date.",
  "Key dates for New York's stablecoin regulation. Graphic: PlainBTC. Source: New York DFS, Dec. 30, 2026."),
 ("ny_deadlines_dec30","chart-new-york-stablecoin-deadlines-dec30-2026.webp",ny_deadlines,
  "Bar chart showing 2 business days for timely redemption, 10 business days for listing notice and 15 business days for a reserve shortfall before liquidation.",
  "Deadlines in business days. Graphic: PlainBTC. Source: New York DFS regulation and coin-listing guidance, Dec. 30, 2026."),
],
K:[
 ("cb_amounts_dec30","chart-coinbase-christmas-loss-dec30-2026.webp",cb_amounts,
  "Bar chart showing $87.5 million lost by Coinbase, $16.2 million in fraudulent deposits prevented and approximately $11 million reversed.",
  "Funds lost, blocked and reversed during the incident. Graphic: PlainBTC. Source: Coinbase, Dec. 29, 2026."),
 ("cb_timeline_dec30","timeline-coinbase-christmas-response-dec30-2026.webp",cb_timeline,
  "Timeline from the first false deposit at 2:45 a.m. ET to the Coinbase fix at 4:09 a.m. ET on Dec. 25, 2026.",
  "Coinbase's response on Dec. 25, 2026. Graphic: PlainBTC. Source: Coinbase, Dec. 29, 2026."),
]}

def build(slug):
    oldp=ROOT/"i18n"/"content"/slug/"figures.json"
    old={x["id"]:x for x in json.loads(oldp.read_text())} if oldp.exists() else {}
    out=ROOT/"assets"/"img"/slug; out.mkdir(parents=True,exist_ok=True)
    result=[]
    for fid,name,fn,alt,cap in FIGS[slug]:
        fn().save(out/name,"WEBP",quality=86,method=6)
        prev=old.get(fid,{})
        al=dict(prev.get("alt",{})); ca=dict(prev.get("caption",{}))
        al["en"]=alt; ca["en"]=cap
        result.append({"id":fid,"src":"/assets/img/%s/%s" % (slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
