"""Mid-article figures for the Jan. 2, 2027 morning articles."""
from pathlib import Path
from PIL import Image, ImageDraw
import json

ROOT = Path(__file__).resolve().parents[1]
A = "alby-confirms-bitcoin-theft-cloud-wallets-shutdown-jan-2027"
B = "peckshield-december-2026-crypto-hacks-206-million-86-incidents"

def helpers():
    from make_evening_figures_dec28 import txt, footer, SERIF
    return txt, footer, SERIF

def alby_chart():
    txt,footer,S=helpers()
    bg=(255,239,179);ink=(73,44,32);orange=(213,94,48);teal=(35,115,112);white=(255,251,235)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"449 payments traced to one Bitcoin address",46,True,ink,fontpath=S,width=1090)
    txt(d,(55,99),"Alex Thorn's count during the Alby incident: about 3.23 BTC in total",25,fill=ink,width=1090)
    x0=55
    widths=[1090*240/449,1090*209/449]
    d.rectangle([55,165,55+widths[0]-4,285],fill=orange)
    d.rectangle([55+widths[0]+4,165,1145,285],fill=teal)
    txt(d,(80,225),"240",66,True,white,anchor="lm")
    txt(d,(55+widths[0]+30,225),"209",66,True,white,anchor="lm")
    for i,(c,title,sub) in enumerate([
      (orange,"On-chain balance sweeps",["Funds taken from wallets","holding Bitcoin on the blockchain"]),
      (teal,"Lightning swap-outs",["Funds moved from Lightning channels","into on-chain Bitcoin"])]):
        x=55+i*555
        d.rounded_rectangle([x,310,x+535,470],radius=16,fill=white)
        d.rounded_rectangle([x+24,334,x+46,356],radius=5,fill=c)
        txt(d,(x+60,320),title,29,True,ink,width=450)
        for j,l in enumerate(sub):
            txt(d,(x+27,375+j*35),l,24,fill=ink,width=480)
    txt(d,(55,516),"Outside estimate: Alby has not publicly linked this address to the breach.",23,fill=ink,width=1090)
    footer(d,"Source: Alex Thorn (Galaxy), as reported by The Hacker News, Jan. 2, 2027.",ink)
    return im

def alby_fact():
    txt,footer,S=helpers()
    bg=(128,48,74);ink=(255,247,232);white=(255,245,225);dark=(92,35,57);gold=(255,207,112);pink=(255,191,176)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"What Alby asked its users to do",47,True,ink,fontpath=S,width=1090)
    txt(d,(55,100),"Guidance reported on Jan. 2, 2027",25,fill=ink)
    for i,(title,ls) in enumerate([
      ("Alby Cloud customers",["Contact Alby at","support@getalby.com","Alby will also contact","affected users directly."]),
      ("Self-hosted, linked wallets",["Shut down the wallet","for now, as a precaution.","No instruction to close","Lightning channels."])]):
        x=55+i*555
        d.rounded_rectangle([x,153,x+535,425],radius=18,fill=white)
        txt(d,(x+30,180),title,32,True,dark,width=475)
        for j,l in enumerate(ls):
            y=240+j*36+(14 if j>=2 else 0)
            txt(d,(x+30,y),l,26,j==1 and i==0,dark,width=475)
    d.rounded_rectangle([55,449,1145,550],radius=18,fill=gold)
    txt(d,(600,499),"Never share a seed phrase or password",38,True,dark,anchor="mm",width=1030)
    footer(d,"Source: Alby announcements, as reported by The Hacker News.",ink)
    return im

def peck_chart():
    txt,footer,S=helpers()
    bg=(246,235,220);ink=(65,46,91);pur=(116,79,164);light=(165,132,199);grid=(222,208,192)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"Largest crypto hacks of December 2026",46,True,ink,fontpath=S,width=1090)
    txt(d,(55,100),"Estimated losses in US dollars; PeckShield and Coinbase reported different amounts",25,fill=ink,width=1090)
    rows=[("Coinbase",80,"$80M"),("Bitpanda",37,"$37M"),("Paribu",13.58,"$13.58M"),("Bittensor",12.34,"$12.34M")]
    for i,(n,v,l) in enumerate(rows):
        y=158+i*88
        txt(d,(55,y+30),n,29,True,ink,anchor="lm")
        d.rectangle([240,y,240+v/80*735,y+60],fill=pur if i==0 else light)
        txt(d,(255+v/80*735,y+30),l,29,True,ink,anchor="lm")
    txt(d,(55,525),"Coinbase reported its own loss at about $87.5 million in corporate funds.",23,fill=ink,width=1090)
    footer(d,"Sources: PeckShield figures reported by Crypto Briefing and Cointelegraph.",ink)
    return im

def peck_months():
    txt,footer,S=helpers()
    bg=(30,83,76);ink=(255,248,224);lime=(224,239,133);mint=(147,211,183);light=(62,116,105);white=(255,248,224)
    im=Image.new("RGB",(1200,630),bg);d=ImageDraw.Draw(im)
    txt(d,(55,33),"Fewer losses, more incidents",47,True,ink,fontpath=S,width=1090)
    txt(d,(55,100),"PeckShield's monthly crypto hack tallies, 2026",25,fill=ink)
    d.rounded_rectangle([55,150,700,550],radius=18,fill=white)
    d.rounded_rectangle([725,150,1145,550],radius=18,fill=light)
    txt(d,(85,173),"Major incidents",30,True,bg)
    for i,(m,v) in enumerate([("October",56),("November",64),("December",86)]):
        cx=165+i*213;base=493;h=v/86*220
        d.rectangle([cx-65,base-h,cx+65,base],fill=(40,126,107) if i<2 else (204,112,54))
        txt(d,(cx,base-h-12),str(v),32,True,bg,anchor="ms")
        txt(d,(cx,520),m,23,False,bg,anchor="mm")
    txt(d,(755,173),"Dollar losses",30,True,ink)
    txt(d,(755,235),"November",23,fill=ink)
    txt(d,(755,266),"$274.9M",53,True,ink,width=360)
    txt(d,(755,353),"December",23,fill=ink)
    txt(d,(755,384),"$206.1M",53,True,lime,width=360)
    txt(d,(755,490),"Down about 25%",28,True,ink,width=360)
    footer(d,"Sources: Cointelegraph, Crypto Briefing and StalkChain, citing PeckShield.",ink)
    return im

FIGS={
A:[
("alby_transfers_jan2","chart-alby-transfers-jan2-2027.webp",alby_chart,
"Stacked bar chart of 449 payments traced to one Bitcoin address, totaling about 3.23 BTC: 240 on-chain balance sweeps and 209 Lightning swap-outs.",
"Breakdown of payments traced by Alex Thorn. Graphic: PlainBTC. Data: The Hacker News."),
("alby_guidance_jan2","fact-alby-guidance-jan2-2027.webp",alby_fact,
"Fact card showing Alby's guidance for cloud customers and linked self-hosted wallets, and its warning never to share a seed phrase or password.",
"Alby's instructions to users after the breach. Graphic: PlainBTC. Data: The Hacker News."),
],
B:[
("peckshield_top_jan2","chart-peckshield-top-hacks-dec-2026.webp",peck_chart,
"Bar chart of December 2026 hack losses: Coinbase $80 million, Bitpanda $37 million, Paribu $13.58 million and Bittensor $12.34 million.",
"The four largest December incidents in PeckShield's tally. Graphic: PlainBTC. Data: Crypto Briefing and Cointelegraph."),
("peckshield_months_jan2","chart-peckshield-monthly-hacks-dec-2026.webp",peck_months,
"Chart showing 56 major hacks in October, 64 in November and 86 in December 2026, with dollar losses falling from $274.9 million in November to $206.1 million in December.",
"Number of incidents and dollar losses in recent monthly tallies. Graphic: PlainBTC. Data: PeckShield figures reported by Cointelegraph, Crypto Briefing and StalkChain."),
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
