"""Mid-article figures for the Jan. 1, 2027 evening articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json

ROOT = Path(__file__).resolve().parents[1]
A = "bitcoin-falls-below-48000-briefly-under-47000-jan-1-2027"
B = "china-cross-border-gambling-rules-crypto-transfers-jan-2027"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def data():
    return json.loads((ROOT/"tools/data/coinbase-jan1-2027-evening.json").read_text())

def btc_chart():
    txt,footer,S=helpers()
    bg=(222,247,235);ink=(18,67,57);green=(21,122,103);red=(201,66,72);white=(255,253,245);grid=(190,222,207)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"Bitcoin price on Jan. 1, 2027",48,True,ink,fontpath=S,width=1090)
    txt(d,(55,99),"Coinbase BTC/USD, hourly closing prices",25,fill=ink)
    rows=data()["BTC-USD"]
    vals=[rows[0][3]]+[r[4] for r in rows]
    x0,x1,y0,y1=150,1040,155,515
    def X(i):return x0+(x1-x0)*i/24
    def Y(v):return y1-(v-46500)/3500*(y1-y0)
    for v in [47000,48000,49000,50000]:
        y=Y(v)
        d.line([(x0,y),(x1,y)],fill=grid,width=2)
        txt(d,(x0-18,y),f"${v:,}",21,fill=ink,anchor="rm")
    pts=[(X(i),Y(v)) for i,v in enumerate(vals)]
    d.polygon([(x0,y1)]+pts+[(x1,y1)],fill=(184,229,208))
    d.line(pts,fill=green,width=6,joint="curve")
    for i,name in [(0,"Start $49,315.77"),(24,"End $47,320.01")]:
        x,y=pts[i]
        d.ellipse([x-8,y-8,x+8,y+8],fill=ink)
    txt(d,(X(1),Y(49750)),"Start $49,315.77",23,True,ink)
    txt(d,(X(24)+8,Y(47320)),"",20,fill=ink)
    # Mark the actual intraday low separately from hourly closes.
    lx,ly=X(23+17/60+1),Y(46974.85)
    lx=X(23+17/60)
    d.ellipse([lx-9,ly-9,lx+9,ly+9],fill=red)
    d.line([(lx-12,ly),(X(19.2),ly)],fill=red,width=2)
    txt(d,(X(19),ly),"Intraday low $46,974.85",23,True,red,anchor="rm")
    txt(d,(X(21)-18,Y(47800)),"End $47,320.01",23,True,ink,anchor="rm")
    for h in [0,4,8,12,16,20,24]:
        txt(d,(X(h),535),f"{h:02d}:00",20,fill=ink,anchor="mm")
    txt(d,(1145,535),"UTC",20,True,ink,anchor="rm")
    footer(d,"Source: Coinbase Exchange hourly and minute price data, Jan. 1, 2027.",ink)
    return im

def alt_chart():
    txt,footer,S=helpers()
    bg=(255,231,211);ink=(91,39,38);white=(255,250,240);red=(190,65,65)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Bitcoin, ether and Solana on Jan. 1, 2027",46,True,ink,fontpath=S,width=1090)
    txt(d,(55,101),"Coinbase prices during the Jan. 1 UTC day",25,fill=ink)
    rows=[
      ("Bitcoin","$49,315.77","$47,320.01",4.0,(176,57,61)),
      ("Ether","$1,597.13","$1,548.18",3.1,(207,91,65)),
      ("Solana","$59.71","$58.56",1.9,(119,63,105)),
    ]
    for i,(name,start,end,v,c) in enumerate(rows):
        y=151+i*137
        d.rounded_rectangle([55,y,1145,y+122],radius=16,fill=white)
        txt(d,(80,y+20),name,28,True,ink)
        txt(d,(1120,y+23),f"{start} to {end}",23,fill=ink,anchor="ra")
        endx=82+v/4.0*850
        d.rounded_rectangle([82,y+65,endx,y+103],radius=8,fill=c)
        label="4%" if v==4 else f"{v:.1f}%"
        txt(d,(endx+18,y+84),"Down "+label,27,True,c,anchor="lm")
    footer(d,"Source: Coinbase Exchange hourly price data, Jan. 1, 2027.",ink)
    return im

def china_fact():
    txt,footer,S=helpers()
    bg=(255,219,232);ink=(91,30,76);white=(255,250,242);pur=(131,44,107);teal=(30,105,105)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"China's new cross-border gambling rules",46,True,ink,fontpath=S,width=1090)
    txt(d,(55,99),"Article 18: activities monitored to stop gambling funds from moving",25,fill=ink)
    cards=[
      ("01","Illegal payment services",["Payments, settlement or guarantees","through illegal platforms"]),
      ("02","Fake trade and transactions",["Fictitious deals used","to help move money"]),
      ("03","Virtual currency transfers",["Use of cryptocurrency","to transfer funds"]),
      ("04","Other financial services",["Any other funding services","for cross-border gambling"]),
    ]
    for i,(n,t,ls) in enumerate(cards):
        x=55+(i%2)*555;y=153+(i//2)*199
        c=pur if i==2 else white
        fg=white if i==2 else ink
        d.rounded_rectangle([x,y,x+535,y+180],radius=18,fill=c)
        txt(d,(x+27,y+25),n,24,True,(255,215,232) if i==2 else teal)
        txt(d,(x+80,y+20),t,31,True,fg,width=430)
        for j,l in enumerate(ls):
            txt(d,(x+80,y+79+j*35),l,24,fill=fg,width=430)
    footer(d,"Source: Chinese State Council regulations, effective Jan. 1, 2027.",ink)
    return im

def china_timeline():
    txt,footer,S=helpers()
    bg=(37,91,83);ink=(255,249,231);gold=(255,211,113);white=(255,249,235);dark=(30,70,65);light=(57,116,105)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"From approval to enforcement",48,True,ink,fontpath=S,width=1090)
    txt(d,(55,101),"China's regulations on cross-border gambling: 7 chapters, 34 articles",25,fill=ink)
    d.line([(110,260),(1090,260)],fill=gold,width=6)
    steps=[
      ("Oct. 23, 2026","Approved",["State Council","approved the rules"]),
      ("Nov. 23, 2026","Signed",["Premier Li Qiang","signed the order"]),
      ("Nov. 30, 2026","Published",["Government released","the official text"]),
      ("Jan. 1, 2027","In effect",["New monitoring duties","began to apply"]),
    ]
    for i,(date,t,ls) in enumerate(steps):
        cx=190+i*273
        txt(d,(cx,204),date,27,True,gold,anchor="mm",width=255)
        d.ellipse([cx-19,241,cx+19,279],fill=gold if i==3 else white,outline=dark,width=4)
        x=cx-125
        d.rounded_rectangle([x,309,x+250,495],radius=16,fill=gold if i==3 else light)
        fg=dark if i==3 else white
        txt(d,(cx,356),t,31,True,fg,anchor="mm",width=225)
        for j,l in enumerate(ls):
            txt(d,(cx,412+j*32),l,21,fill=fg,anchor="mm",width=225)
    txt(d,(55,534),"Customers can appeal restrictions; measures must be lifted immediately if the review succeeds.",21,fill=ink,width=1090)
    footer(d,"Source: Official text published by the Chinese government.",ink)
    return im

FIGS={
A:[
("btc_jan1_price_chart","chart-btc-jan1-2027-price.webp",btc_chart,
"Line chart of Bitcoin on Coinbase during Jan. 1, 2027, falling from $49,315.77 to $47,320.01, with an intraday low of $46,974.85.",
"Bitcoin's hourly closing prices and intraday low on Jan. 1, 2027. Graphic: PlainBTC. Data: Coinbase Exchange."),
("btc_jan1_altcoins_chart","chart-btc-eth-sol-jan1-2027.webp",alt_chart,
"Bar chart showing daily declines on Jan. 1, 2027: Bitcoin 4%, ether 3.1% and Solana 1.9%.",
"Price changes over the Jan. 1, 2027 UTC day. Graphic: PlainBTC. Data: Coinbase Exchange."),
],
B:[
("china_gambling_funds_fact_jan1","fact-china-gambling-funds-jan1-2027.webp",china_fact,
"Fact card listing four categories monitored under China's cross-border gambling rules, including virtual currency transfers.",
"Activities listed in Article 18 of China's cross-border gambling regulations. Graphic: PlainBTC. Data: Chinese government."),
("china_gambling_timeline_jan1","chart-china-gambling-timeline-jan1-2027.webp",china_timeline,
"Timeline showing China's gambling regulations approved Oct. 23, signed Nov. 23, published Nov. 30, 2026, and effective Jan. 1, 2027.",
"Key dates for China's cross-border gambling regulations. Graphic: PlainBTC. Data: Chinese government."),
]}
def build(slug):
    oldp=ROOT/"i18n"/"content"/slug/"figures.json"
    old={x["id"]:x for x in json.loads(oldp.read_text())} if oldp.exists() else {}
    out=ROOT/"assets"/"img"/slug;out.mkdir(parents=True,exist_ok=True)
    result=[]
    for fid,name,fn,alt,cap in FIGS[slug]:
        fn().save(out/name,"WEBP",quality=86,method=6)
        prev=old.get(fid,{})
        al=dict(prev.get("alt",{}));ca=dict(prev.get("caption",{}))
        al["en"]=alt;ca["en"]=cap
        result.append({"id":fid,"src":"/assets/img/%s/%s"%(slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+chr(10))
