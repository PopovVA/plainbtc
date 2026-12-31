"""Mid-article figures for the Dec. 30, 2026 evening articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json, sys, datetime

ROOT = Path(__file__).resolve().parents[1]
B = "bitcoin-briefly-tops-50000-kraken-coinbase-evening-rally-dec-30-2026"
C = "five-us-agencies-name-cryptography-at-risk-ai-advances-dec-30-2026"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def rally():
    txt, footer, SERIF = helpers()
    data=json.loads((ROOT/"tools/data/kraken-BTCUSD-dec30-2026-evening.json").read_text())
    bg=(255,248,225); ink=(53,48,39); red=(190,65,39); green=(20,120,91); grid=(232,218,184)
    im=Image.new("RGB",(1200,630),bg); d=ImageDraw.Draw(im)
    txt(d,(55,30),"Bitcoin price on Kraken, Dec. 30, 2026",44,True,ink,fontpath=SERIF)
    txt(d,(55,91),"Hourly closing prices until 4 p.m., then five-minute closing prices. US Eastern Time.",22,fill=ink,width=1090)
    x0,x1,y0,y1=150,1135,155,510
    pts=data["points"]; t0=pts[0][0]; t1=pts[-1][0]
    lo,hi=47900,50300
    X=lambda t:x0+(t-t0)/(t1-t0)*(x1-x0)
    Y=lambda v:y1-(v-lo)/(hi-lo)*(y1-y0)
    line=[(X(t),Y(v)) for t,v in pts]
    d.polygon(line+[(X(t1),y1),(X(t0),y1)],fill=(241,232,195))
    for v in range(48000,50001,500):
        y=Y(v)
        if v==50000:
            for xx in range(x0,x1,20): d.line([(xx,y),(min(xx+11,x1),y)],fill=red,width=3)
        else: d.line([(x0,y),(x1,y)],fill=grid,width=2)
        txt(d,(x0-14,y),"$"+format(v,","),20,v==50000,red if v==50000 else ink,anchor="rm")
    ET=datetime.timezone(datetime.timedelta(hours=-5))
    for j in range(8):
        t=t0+j*3600
        dt=datetime.datetime.fromtimestamp(t,ET)
        lab=dt.strftime("%I %p").lstrip("0")
        txt(d,(X(t),535),lab,20,fill=ink,anchor="mm")
        d.line([(X(t),y1),(X(t),y1+7)],fill=ink,width=2)
    d.line(line,fill=green,width=5,joint="curve")
    hx=X(data["high_time"]+150); hy=Y(data["high"])
    d.ellipse([hx-9,hy-9,hx+9,hy+9],fill=red,outline=bg,width=3)
    txt(d,(hx-20,hy-2),"Intraday high: $50,146.10",23,True,red,anchor="rm")
    sx=X(t0+4*3600); sy=Y(next(v for t,v in pts if t==t0+4*3600))
    d.ellipse([sx-8,sy-8,sx+8,sy+8],fill=ink)
    txt(d,(sx,sy-22),"4 p.m.: $48,235.40",21,True,ink,anchor="mb")
    footer(d,"Source: Kraken public BTC/USD price data, Dec. 30, 2026.",ink)
    return im

def liquidations():
    txt,footer,SERIF=helpers()
    bg=(36,43,42); cream=(250,244,226); coral=(255,145,111); mint=(126,211,190)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,36),"Liquidations during Bitcoin's early evening climb",41,True,cream,fontpath=SERIF,width=1090)
    txt(d,(55,99),"Approximate values reported before Bitcoin touched $50,000 on Dec. 30, 2026",23,fill=(213,211,196),width=1090)
    for i,(label,val,display,col) in enumerate([
        ("Short positions (bets on a falling price)",32.3,"$32.3 million",coral),
        ("Bullish positions (bets on a rising price)",1.4,"$1.4 million",mint)]):
        y=180+i*155
        txt(d,(58,y),label,27,True,cream)
        w=800*val/32.3
        d.rounded_rectangle([58,y+48,58+w,y+112],radius=8,fill=col)
        txt(d,(78+w,y+80),display,34,True,col,anchor="lm")
    txt(d,(58,520),"Closing a short position requires buying back the asset.",24,fill=cream)
    footer(d,"Source: Bitcoin Magazine, Dec. 30, 2026.",cream)
    return im

def priorities():
    txt,footer,SERIF=helpers()
    bg=(232,239,250)
    ink=(35,40,91); red=(174,57,76); blue=(52,88,166); white=(255,255,252)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,32),"Cryptography named by five US agencies",44,True,ink,fontpath=SERIF,width=1090)
    d.rounded_rectangle([55,112,1145,365],radius=18,fill=white)
    d.rounded_rectangle([55,112,365,365],radius=18,fill=red)
    txt(d,(78,175),"Mitigate",34,True,white,width=265)
    txt(d,(78,218),"immediately",34,True,white,width=265)
    txt(d,(78,280),"Most vulnerable",22,fill=white,width=265)
    for j,s in enumerate(["DSA (Digital Signature Algorithm)","Deprecated Diffie-Hellman groups","Elliptic curve pairing-based cryptography"]):
        y=160+j*65
        d.ellipse([397,y-6,409,y+6],fill=red)
        txt(d,(426,y),s,28,fill=ink,anchor="lm",width=690)
    d.rounded_rectangle([55,385,1145,550],radius=18,fill=white)
    d.rounded_rectangle([55,385,365,550],radius=18,fill=blue)
    txt(d,(78,420),"Transition",34,True,white,width=265)
    txt(d,(78,463),"quickly",34,True,white,width=265)
    txt(d,(397,414),"Other prime-field elliptic curves",28,True,ink,width=720)
    txt(d,(397,457),"Exceptions: P-384 and P-521",24,fill=ink,width=720)
    txt(d,(397,497),"This category includes Bitcoin's secp256k1 curve.",23,fill=blue,width=720)
    footer(d,"Source: Joint statement published by NIST, Dec. 30, 2026; Bitcoin context: BIP 340.",ink)
    return im

def quote():
    txt,footer,SERIF=helpers()
    bg=(255,224,92); ink=(51,42,30); dark=(73,53,111)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(60,40),"US AGENCIES ON THE TIMING OF THE CHANGE",22,True,ink)
    d.rounded_rectangle([55,96,1145,455],radius=6,fill=(255,253,242))
    d.rectangle([55,96,75,455],fill=dark)
    lines=["Our assessment has not changed,","and this call for accelerated","Post Quantum Cryptographic (PQC)","migration should be treated with an","increased sense of urgency and prioritization."]
    for i,l in enumerate(lines):
        txt(d,(112,125+i*61),l,39,True,dark,fontpath=SERIF,width=990)
    txt(d,(60,487),"The Dec. 30 statement sets no new deadline and does not mention Bitcoin.",25,True,ink,width=1080)
    footer(d,"Source: ODNI, ONCD, NSA, CISA and NIST joint statement, Dec. 30, 2026.",ink)
    return im

FIGS={
B:[
("btc_rally_chart_dec30","chart-bitcoin-rally-dec30-2026.webp",rally,
"Line chart of Bitcoin on Kraken on Dec. 30, 2026, rising from $48,235.40 at 4 p.m. ET and reaching an intraday high of $50,146.10.",
"Bitcoin's price on Kraken from noon to 7 p.m. ET on Dec. 30, 2026. Graphic: PlainBTC. Data: Kraken."),
("btc_liquidation_fact_dec30","chart-bitcoin-liquidations-dec30-2026.webp",liquidations,
"Bar chart comparing about $32.3 million in liquidated short positions with about $1.4 million in liquidated bullish positions.",
"Liquidations reported during the earlier part of the climb. Graphic: PlainBTC. Source: Bitcoin Magazine, Dec. 30, 2026."),
],
C:[
("crypto_priorities_dec30","chart-us-agencies-cryptography-priorities-dec30-2026.webp",priorities,
"Diagram showing three categories of cryptography to mitigate immediately and other prime-field elliptic curves, including Bitcoin's secp256k1, to transition quickly.",
"Migration priorities from the joint US government statement. Graphic: PlainBTC. Sources: NIST and BIP 340."),
("crypto_quote_dec30","fact-us-agencies-cryptography-statement-dec30-2026.webp",quote,
"Quote from five US agencies saying their assessment has not changed while calling for accelerated migration with increased urgency.",
"Excerpt from the joint statement. Graphic: PlainBTC. Source: NIST, Dec. 30, 2026."),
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
        result.append({"id":fid,"src":"/assets/img/%s/%s"%(slug,name),"file":name,"w":1200,"h":630,"alt":al,"caption":ca})
        print(name,(out/name).stat().st_size)
    oldp.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")

if __name__=="__main__":
    sys.path.insert(0,str(ROOT/"tools"))
    for s in (sys.argv[1:] or list(FIGS)):
        build(s)
