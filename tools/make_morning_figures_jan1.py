"""Mid-article figures for the Jan. 1, 2027 morning articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json

ROOT = Path(__file__).resolve().parents[1]
A = "relay-pauses-cross-chain-transfers-10-9-million-exploit-jan-2027"
B = "bithumb-police-investigation-unregistered-crypto-lending-jan-2027"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def relay_chart():
    txt,footer,S=helpers()
    bg=(255,241,214);ink=(65,38,32);red=(190,65,43);teal=(25,117,111);white=(255,252,243)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Where about $10 million left Relay",45,True,ink,fontpath=S,width=1090)
    txt(d,(55,99),"Approximate amounts traced across five blockchains on Jan. 1, 2027",24,fill=ink)
    rows=[
      ("Relay payout wallet",9,"About $9 million",red),
      ("Relay deposit contract",1,"About $1 million",teal),
    ]
    for i,(name,v,lab,col) in enumerate(rows):
        y=165+i*150
        txt(d,(65,y),name,29,True,ink)
        d.rounded_rectangle([65,y+46,65+820*v/9,y+112],radius=10,fill=col)
        txt(d,(65+820*v/9+20,y+79),lab,30,True,ink,anchor="lm")
    d.rounded_rectangle([55,475,1145,550],radius=14,fill=white)
    txt(d,(80,512),"None of the traced transfers used Relay's approval contracts.",26,True,ink,anchor="lm",width=1040)
    footer(d,"Source: BeInCrypto trace, Jan. 1, 2027. The trace does not cover the full estimated $10.9 million.",ink)
    return im

def relay_advice():
    txt,footer,S=helpers()
    bg=(33,83,79);white=(255,250,235);ink=(35,57,53);lime=(218,237,167);peach=(255,211,171)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,26),"6,662.8 ETH",76,True,lime,fontpath=S)
    txt(d,(58,145),"Stolen assets swapped into ether, worth about $10.77 million",29,True,white,width=1080)
    txt(d,(58,184),"PeckShield's estimate on Jan. 1, 2027",22,fill=white)
    txt(d,(58,245),"Should users revoke their Relay approvals?",34,True,white,fontpath=S)
    cards=[
      ("RELAY","No action needed","Relay says no user funds are at risk","and approvals need not be revoked.",lime),
      ("BINANCE WALLET","Review and revoke","As a precaution, cancel permissions","previously given to Relay.",peach),
    ]
    for i,(name,big,l1,l2,col) in enumerate(cards):
        x=55+i*555
        d.rounded_rectangle([x,310,x+535,550],radius=20,fill=col)
        txt(d,(x+28,335),name,21,True,ink)
        txt(d,(x+28,380),big,45,True,ink,fontpath=S,width=480)
        txt(d,(x+28,460),l1,23,fill=ink,width=480)
        txt(d,(x+28,494),l2,23,fill=ink,width=480)
    footer(d,"Sources: BeInCrypto (PeckShield), Relay Status and TokenPost, Jan. 1, 2027.",white)
    return im

def bithumb_fact():
    txt,footer,S=helpers()
    bg=(232,228,250);ink=(56,39,105);pur=(105,78,177);yel=(255,211,87);white=(255,254,249)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,34),"Bithumb's original crypto lending terms",45,True,ink,fontpath=S,width=1090)
    txt(d,(55,97),"Lending Plus launched in July 2025",25,fill=ink)
    d.rounded_rectangle([55,150,480,550],radius=22,fill=ink)
    txt(d,(267,285),"4x",145,True,yel,anchor="mm",fontpath=S)
    txt(d,(267,410),"maximum loan relative",26,True,white,anchor="mm",width=380)
    txt(d,(267,447),"to collateral value",26,True,white,anchor="mm",width=380)
    rows=[("500 million won","Maximum borrowing per person"),("30 days","Maximum loan duration"),("0.05%","Daily fee, as a share of the amount borrowed")]
    for i,(big,sub) in enumerate(rows):
        y=150+i*137
        d.rounded_rectangle([500,y,1145,y+126],radius=18,fill=white)
        txt(d,(530,y+15),big,43,True,pur,fontpath=S,width=585)
        txt(d,(530,y+78),sub,23,fill=ink,width=585)
    footer(d,"Sources: Seoul Shinmun and GNcrypto, Jan. 1, 2027. Terms were later reduced.",ink)
    return im

def bithumb_chart():
    txt,footer,S=helpers()
    bg=(255,248,226);ink=(83,49,31);orange=(219,105,49);green=(54,126,119);white=(255,255,250)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"21,301 forced liquidations",55,True,ink,fontpath=S)
    txt(d,(55,110),"Bithumb crypto lending service through September 2025",25,fill=ink)
    groups=[
      ("Customers aged 30 or younger",9709,"9,709","45.6%",orange),
      ("Remaining liquidations",21301-9709,"11,592","54.4%",green),
    ]
    x=55;total=1090
    w1=total*9709/21301
    d.rectangle([x,180,x+w1,290],fill=orange)
    d.rectangle([x+w1,180,x+total,290],fill=green)
    txt(d,(x+w1/2,235),"45.6%",43,True,white,anchor="mm")
    txt(d,(x+w1+(total-w1)/2,235),"54.4%",43,True,white,anchor="mm")
    for i,(name,v,num,pct,col) in enumerate(groups):
        xx=55+i*555
        d.rounded_rectangle([xx,320,xx+535,465],radius=18,fill=white)
        d.ellipse([xx+25,350,xx+51,376],fill=col)
        txt(d,(xx+65,347),name,25,True,ink,width=445)
        txt(d,(xx+27,394),num,46,True,ink,fontpath=S)
    txt(d,(55,515),"The service had 34,153 users in September 2025.",28,True,ink)
    footer(d,"Source: GNcrypto, Jan. 1, 2027. Remainder and 54.4% calculated by PlainBTC.",ink)
    return im

FIGS={
A:[
("relay_funds_chart_jan1","chart-relay-traced-funds-jan1-2027.webp",relay_chart,
"Bar chart showing about $9 million taken from a Relay payout wallet and about $1 million from its deposit contract.",
"Funds traced from Relay across five blockchains. Graphic: PlainBTC. Data: BeInCrypto."),
("relay_advice_fact_jan1","fact-relay-approvals-jan1-2027.webp",relay_advice,
"Fact card showing stolen assets converted into 6,662.8 ETH and the different advice from Relay and Binance Wallet about revoking approvals.",
"Converted stolen assets and advice on wallet permissions. Graphic: PlainBTC. Data: BeInCrypto, Relay and TokenPost."),
],
B:[
("bithumb_terms_fact_jan1","fact-bithumb-lending-terms-jan1-2027.webp",bithumb_fact,
"Fact card of Bithumb's original lending terms: loans up to four times collateral, a 500 million won maximum, up to 30 days and a 0.05% daily fee.",
"Original terms of Bithumb's crypto lending service. Graphic: PlainBTC. Data: Seoul Shinmun and GNcrypto."),
("bithumb_liquidations_chart_jan1","chart-bithumb-liquidations-jan1-2027.webp",bithumb_chart,
"Chart dividing 21,301 forced liquidations into 9,709 cases involving customers aged 30 or younger and 11,592 remaining cases.",
"Bithumb forced liquidations through September 2025. Graphic: PlainBTC. Data: GNcrypto."),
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
