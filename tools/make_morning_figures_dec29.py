#!/usr/bin/env python3
"""Mid-article figures for the Dec. 29, 2026 morning articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys
from make_evening_figures_dec28 import txt, footer, SERIF

ROOT = Path(__file__).resolve().parents[1]
E = "bitcoin-etfs-147-8-million-inflow-dec-28-third-straight-day-dec-2026"
K = "south-korea-fsc-blockchain-network-separation-exemptions-january-2027-dec-2026"
DATA = json.loads((ROOT / "tools/data/farside-btc-etf-dec15-28-2026.json").read_text())

def arrow(d, x1, x2, y, c, w=6):
    d.line([(x1,y),(x2-12,y)], fill=c, width=w)
    d.polygon([(x2,y),(x2-25,y-16),(x2-25,y+16)], fill=c)

def etf_daily():
    bg=(255,249,219); ink=(45,35,55); pos=(14,128,112); neg=(211,63,105)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,30),"US spot Bitcoin ETF daily net flows",40,True,ink,fontpath=SERIF)
    txt(d,(55,85),"US$ millions. Dec. 15 to Dec. 28, 2026 trading sessions.",22,fill=ink)
    zero=325; scale=175/300
    step=1015/len(DATA["daily"])
    d.rounded_rectangle([125+step*6,120,1140,552],radius=15,fill=(233,242,216))
    for v in [-200,0,200]:
        y=zero-v*scale
        d.line([(125,y),(1140,y)],fill=ink if v==0 else (225,213,177),width=2 if v==0 else 1)
        txt(d,(112,y),str(v),18,fill=ink,anchor="rm")
    for i,(day,v) in enumerate(DATA["daily"]):
        cx=125+step*(i+.5); y=zero-v*scale
        d.rectangle([cx-34,min(y,zero),cx+34,max(y,zero)],fill=pos if v>0 else neg)
        label=("+%0.1f" % v) if v>0 else ("%.1f" % v)
        txt(d,(cx,y-8 if v>0 else y+8),label,22,True,ink,anchor="mb" if v>0 else "mt")
        txt(d,(cx,535),day,19,True,ink,anchor="mm")
    footer(d,"Source: Farside Investors. Markets closed on weekends and Dec. 25.",ink)
    return im

def etf_funds():
    bg=(76,20,91); white=(255,246,226); pink=(255,132,178); yellow=(255,224,83); mint=(132,230,207)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"MONDAY, DEC. 28, 2026",21,True,yellow)
    txt(d,(55,72),"Where the Bitcoin ETF money went",43,True,white,fontpath=SERIF,width=1090)
    rows=[("BlackRock IBIT",78.1,yellow),("Fidelity FBTC",67.6,pink),("Grayscale Bitcoin Mini Trust",2.1,mint)]
    for i,(name,v,c) in enumerate(rows):
        y=160+i*105
        txt(d,(55,y),name,25,True,white)
        w=850*v/78.1
        d.rounded_rectangle([55,y+37,55+max(w,8),y+82],radius=4,fill=c)
        txt(d,(70+max(w,8),y+59),"+$%.1fM" % v,28,True,c,anchor="lm")
    d.line([(55,477),(1145,477)],fill=(139,83,151),width=2)
    txt(d,(55,496),"+$147.8 million total",36,True,yellow)
    txt(d,(1145,515),"Other tracked funds: zero net flow",22,fill=white,anchor="rm",width=560)
    footer(d,"Source: Farside Investors, Dec. 28, 2026",white)
    return im

def block(d,x,y,w,h,fill,outline=None):
    d.rounded_rectangle([x,y,x+w,y+h],radius=18,fill=fill,outline=outline,width=3 if outline else 1)

def korea_connection():
    bg=(224,247,248); ink=(8,65,78); teal=(0,132,143); orange=(244,126,74)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"How approved Korean financial firms must connect",39,True,ink,fontpath=SERIF,width=1090)
    txt(d,(55,92),"A required separation between internal systems and blockchain networks",23,fill=ink)
    block(d,55,175,315,360,ink)
    d.polygon([(212,220),(100,278),(325,278)],fill=bg)
    for j in range(4):
        x=116+j*58
        d.rectangle([x,290,x+25,365],fill=bg)
    d.rectangle([95,375,330,390],fill=bg)
    txt(d,(212,425),"Internal systems",28,True,(255,255,255),anchor="mm",width=280)
    txt(d,(212,468),"and company ledgers",23,fill=bg,anchor="mm",width=280)
    arrow(d,380,455,350,teal)
    block(d,465,175,270,360,(255,255,255),teal)
    d.polygon([(600,218),(675,246),(665,323),(600,378),(535,323),(525,246)],fill=orange)
    d.line([(568,296),(591,320),(635,270)],fill=(255,255,255),width=9)
    txt(d,(600,416),"Secured interface",26,True,ink,anchor="mm",width=245)
    txt(d,(600,457),"Dedicated connection",21,fill=ink,anchor="mm",width=245)
    txt(d,(600,488),"with security controls",21,fill=ink,anchor="mm",width=245)
    arrow(d,745,820,350,teal)
    block(d,830,175,315,360,teal)
    for j in range(3):
        x=855+j*93
        if j<2: d.line([(x+65,300),(x+97,300)],fill=bg,width=8)
        d.rounded_rectangle([x,263,x+70,335],radius=10,fill=bg)
        d.rectangle([x+23,286,x+47,312],fill=teal)
    txt(d,(987,425),"Blockchain",29,True,(255,255,255),anchor="mm")
    txt(d,(987,468),"Minimum necessary data",21,fill=bg,anchor="mm",width=280)
    footer(d,"Source: South Korea Financial Services Commission, Dec. 29, 2026",ink)
    return im

def korea_facts():
    bg=(255,236,229); ink=(92,35,28); green=(21,112,91)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"South Korea's blockchain sandbox: January 2027",39,True,ink,fontpath=SERIF,width=1090)
    block(d,55,115,530,430,(255,255,250))
    block(d,615,115,530,430,ink)
    txt(d,(90,145),"ELIGIBLE FOR TESTING",25,True,green)
    txt(d,(650,145),"EXCLUDED FOR NOW",25,True,(255,190,145))
    left=["Money transfers","Payments and settlement","Foreign remittances","Financial product issuance","Transaction automation"]
    for i,s in enumerate(left):
        y=211+i*64
        d.ellipse([92,y+2,120,y+30],fill=green)
        d.line([(99,y+16),(105,y+22),(114,y+10)],fill=(255,255,255),width=3)
        txt(d,(140,y+16),s,27,fill=ink,anchor="lm",width=415)
    txt(d,(650,211),"Stablecoins",64,True,(255,255,250),width=460,fontpath=SERIF)
    for i,s in enumerate(["Issuance, transfers, payments","and remittances using stablecoins","will be reviewed separately.","No review date was given."]):
        txt(d,(650,315+i*45),s,25,fill=(255,236,229),width=460)
    footer(d,"Sources: South Korea FSC; The Block, Dec. 29, 2026",ink)
    return im

FIGS={
E:[
 ("etf_daily_dec29","chart-bitcoin-etf-daily-flows-dec29-2026.webp",etf_daily,
  "Bar chart of daily US spot Bitcoin ETF flows from Dec. 15 to Dec. 28, 2026, showing three positive sessions on Dec. 23, Dec. 24 and Dec. 28.",
  "Daily net flows into and out of US spot Bitcoin ETFs. Chart: PlainBTC. Source: Farside Investors."),
 ("etf_funds_dec29","fact-bitcoin-etf-funds-dec28-2026.webp",etf_funds,
  "Horizontal bars showing Dec. 28, 2026 inflows: BlackRock IBIT $78.1 million, Fidelity FBTC $67.6 million and Grayscale Bitcoin Mini Trust $2.1 million, totaling $147.8 million.",
  "Net inflows by fund on Dec. 28, 2026. Graphic: PlainBTC. Source: Farside Investors."),
],
K:[
 ("korea_connection_dec29","compare-korea-blockchain-connection-dec29-2026.webp",korea_connection,
  "Diagram showing a financial company's internal systems connecting through a secured interface system to a blockchain that stores only the minimum necessary data.",
  "Required connection setup for exempt financial companies. Graphic: PlainBTC. Source: South Korea Financial Services Commission, Dec. 29, 2026."),
 ("korea_facts_dec29","fact-korea-blockchain-scope-dec29-2026.webp",korea_facts,
  "Fact card listing services eligible for South Korea's blockchain sandbox from January 2027, while stablecoin services remain excluded for now.",
  "What the planned exemptions cover and exclude. Graphic: PlainBTC. Sources: South Korea FSC and The Block, Dec. 29, 2026."),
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
        al.setdefault("en",alt); ca.setdefault("en",cap)
        result.append({"id":fid,"src":"/assets/img/%s/%s" % (slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
