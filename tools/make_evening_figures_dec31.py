"""Mid-article figures for the Dec. 31, 2026 evening articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, datetime

ROOT = Path(__file__).resolve().parents[1]
B = "bitcoin-falls-below-50000-bond-yields-copper-tariffs-dec-31-2026"
V = "crypto-venture-funding-falls-40-percent-2026-prediction-markets-dec-2026"

def load_btc():
    rows=json.loads((ROOT/"tools/data/coinbase-btc-hourly-dec31-2026.json").read_text())
    start=int(datetime.datetime(2026,12,31,tzinfo=datetime.timezone.utc).timestamp())
    return [r for r in sorted(rows) if start <= r[0] < start+23*3600]

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def btc_chart():
    txt,footer,SERIF=helpers()
    bg=(255,244,226);ink=(92,35,55);red=(176,47,78);green=(45,123,105)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,30),"Bitcoin on Dec. 31, 2026 (UTC)",44,True,ink,fontpath=SERIF)
    txt(d,(55,91),"Hourly BTC/USD candles on Coinbase, from 00:00 to 23:00 UTC",23,fill=ink)
    x0,x1=150,1135;top,bottom=150,515
    def y(v):return bottom-(v-48500)/(52500-48500)*(bottom-top)
    for v in [48500,49000,49500,50000,50500,51000,51500,52000,52500]:
        yy=y(v)
        d.line([(x0,yy),(x1,yy)],fill=(150,91,83) if v==50000 else (239,221,195),width=3 if v==50000 else 1)
        txt(d,(x0-15,yy),"$%s"%format(v,","),19,v==50000,ink,anchor="rm")
    rows=load_btc();step=(x1-x0)/len(rows)
    for i,r in enumerate(rows):
        ts,lo,hi,op,cl,_=r
        cx=x0+step*(i+.5);c=green if cl>=op else red
        d.line([(cx,y(hi)),(cx,y(lo))],fill=c,width=3)
        a,b=sorted([y(op),y(cl)])
        d.rectangle([cx-12,a,cx+12,max(b,a+2)],fill=c)
    # Labels are placed clear of the candles.
    hx=x0+step*1.5
    txt(d,(hx+25,y(51656.6)-3),"High $51,657",22,True,ink,anchor="lm")
    lx=x0+step*16.5
    txt(d,(lx-25,y(48800)+3),"Low $48,800",21,True,ink,anchor="rm")
    for hr in [0,4,8,12,16]:
        txt(d,(x0+step*hr,545),"%02d:00"%hr,19,fill=ink,anchor="mm")
    txt(d,(x1,545),"23:00 UTC",19,fill=ink,anchor="rm")
    footer(d,"Source: Coinbase Exchange hourly BTC-USD data, Dec. 31, 2026.",ink)
    return im

def btc_facts():
    txt,footer,SERIF=helpers()
    bg=(83,43,93);ink=(61,35,69);white=(255,248,234);copper=(238,155,96)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,35),"Other markets on Dec. 31, 2026",44,True,white,fontpath=SERIF)
    txt(d,(55,96),"The final US trading session of the year",23,fill=white)
    cards=[
      ("5.21%","10 year US Treasury yield","Up from 5.06% late Wednesday"),
      ("+7.1%","Brent crude oil","Settled at $90.33 a barrel"),
      ("+10.1%","Copper","15% tariff starts Jan. 1, 2027"),
      ("-0.9%","S&P 500","Fourth consecutive daily decline"),
    ]
    for i,(big,title,sub) in enumerate(cards):
        x=55+(i%2)*555;yy=150+(i//2)*205
        d.rounded_rectangle([x,yy,x+535,yy+187],radius=20,fill=white)
        d.rounded_rectangle([x+22,yy+25,x+31,yy+162],radius=4,fill=copper)
        txt(d,(x+53,yy+20),big,69,True,ink,fontpath=SERIF)
        txt(d,(x+54,yy+105),title,27,True,ink,width=460)
        txt(d,(x+54,yy+143),sub,22,fill=ink,width=460)
    footer(d,"Source: Associated Press, Dec. 31, 2026.",white)
    return im

def vc_chart():
    txt,footer,SERIF=helpers()
    bg=(229,239,255);ink=(35,48,112);blue=(64,94,190);orange=(222,104,69)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"Crypto venture funding by quarter, 2026",44,True,ink,fontpath=SERIF)
    txt(d,(55,93),"Billions of US dollars",23,fill=ink)
    vals=[4.42,2.6,3.22,1.82];labels=["$4.42 billion","$2.6 billion","$3.22 billion","$1.82 billion"]
    base=505
    for i,v in enumerate(vals):
        cx=190+i*273;hh=v/4.42*315
        d.rectangle([cx-83,base-hh,cx+83,base],fill=orange if i==3 else blue)
        txt(d,(cx,base-hh-13),labels[i],29,True,ink,anchor="ms")
        txt(d,(cx,base+28),"Q%d"%(i+1),26,True,ink,anchor="mm")
    d.line([(70,base),(1130,base)],fill=ink,width=2)
    footer(d,"Source: The Block, Dec. 31, 2026.",ink)
    return im

def vc_facts():
    txt,footer,SERIF=helpers()
    bg=(250,221,231);ink=(86,35,78);a=(173,139,178);b=(176,55,112);white=(255,247,249)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"Infrastructure and token sales raised less",43,True,ink,fontpath=SERIF)
    txt(d,(55,92),"Comparison of funding in 2025 and 2026",23,fill=ink)
    groups=[
      ("Crypto infrastructure",3000,[("2025",3000,"$3 billion"),("2026",687,"$687 million")]),
      ("Token sales",1840,[("2025",1840,"$1.84 billion"),("2026",332,"$332 million")]),
    ]
    for g,(title,mx,rows) in enumerate(groups):
        yy=145+g*208
        d.rounded_rectangle([55,yy,1145,yy+190],radius=18,fill=white)
        txt(d,(80,yy+17),title,27,True,ink)
        for j,(yr,v,lab) in enumerate(rows):
            by=yy+66+j*57
            txt(d,(80,by+20),yr,22,True,ink,anchor="lm")
            w=v/3000*780
            d.rectangle([165,by,165+w,by+41],fill=a if j==0 else b)
            txt(d,(180+w,by+20),lab,23,True,ink,anchor="lm")
    footer(d,"Source: The Block, Dec. 31, 2026.",ink)
    return im

FIGS={
B:[
("btc_reversal_chart_dec31","chart-bitcoin-reversal-dec31-2026.webp",btc_chart,
"Hourly candlestick chart showing Bitcoin rising to $51,657 on Dec. 31, 2026, then falling below $50,000 to a low of $48,800.",
"Bitcoin hourly prices on Dec. 31, 2026, through 23:00 UTC. Graphic: PlainBTC. Data: Coinbase Exchange."),
("btc_reversal_facts_dec31","fact-markets-dec31-2026.webp",btc_facts,
"Fact card for Dec. 31, 2026: 10 year Treasury yield 5.21%, Brent crude up 7.1%, copper up 10.1% and S&P 500 down 0.9%.",
"Bond yields, commodities and stocks on the last US trading day of 2026. Graphic: PlainBTC. Data: Associated Press."),
],
V:[
("vc_quarterly_chart_dec31","chart-crypto-venture-funding-quarters-2026.webp",vc_chart,
"Bar chart of crypto venture funding in 2026: $4.42 billion in Q1, $2.6 billion in Q2, $3.22 billion in Q3 and $1.82 billion in Q4.",
"Crypto venture funding by quarter in 2026. Graphic: PlainBTC. Data: The Block."),
("vc_decline_facts_dec31","compare-crypto-infrastructure-token-sales-2026.webp",vc_facts,
"Comparison chart: crypto infrastructure funding fell from $3 billion in 2025 to $687 million in 2026, and token sales fell from $1.84 billion to $332 million.",
"Infrastructure funding and token sales in 2025 and 2026. Graphic: PlainBTC. Data: The Block."),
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
