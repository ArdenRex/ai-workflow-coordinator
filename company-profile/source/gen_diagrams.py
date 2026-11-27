import sys
out=sys.argv[1]
BG="#0B0B0D";P="#141418";P2="#1B1B21";B="#2A2A31";C="#FF5A4E";W="#F4EFE8";G="#8E8E98";GR="#4ADE80";AM="#F5B84B"
F="font-family=\"Inter,Helvetica,Arial,sans-serif\""
def head(w,h,defs=""):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}"><defs><marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{G}"/></marker><marker id="arc" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0 0L10 5L0 10z" fill="{C}"/></marker>{defs}</defs><rect width="{w}" height="{h}" fill="{BG}"/>'
FM=1.22
def t(x,y,s,sz=14,fill=W,w=500,anc="start",ls=0):
    sz=round(sz*FM,1) if sz<=18 else sz
    return f'<text x="{x}" y="{y}" {F} font-size="{sz}" font-weight="{w}" fill="{fill}" text-anchor="{anc}" letter-spacing="{ls}">{s}</text>'
def box(x,y,w,h,fill=P,stroke=B,dash=False,r=10,sw=1):
    d=' stroke-dasharray="5 4"' if dash else ''
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>'
def tag(x,y,st):
    c,sx,wd={"A":(GR,"AVAILABLE NOW",112),"D":("#7CB4FF","IN DEVELOPMENT",118),"P":(AM,"PLANNED",70)}[st]
    return f'<rect x="{x}" y="{y}" width="{wd}" height="16" rx="8" fill="none" stroke="{c}" stroke-width="1"/>'+t(x+wd/2,y+11.5,sx,9,c,600,"middle",0.8)
def wrap(x,y,txt,n,sz=11,fill=G,lh=15):
    ws=txt.split();lines=[];cur=""
    for w in ws:
        if len(cur)+len(w)+1>n and cur: lines.append(cur);cur=w
        else: cur=(cur+" "+w).strip()
    lines.append(cur)
    return "".join(t(x,y+i*lh,l,sz,fill,400) for i,l in enumerate(lines))
def end(): return "</svg>"

# 1 ARCHITECTURE
s=head(1000,720)
s+=t(40,48,"SYSTEM ARCHITECTURE",12,C,600,ls=2)+t(40,78,"Six layers, one governed execution boundary",24,W,600)
layers=[("1","Business Intelligence Layer","Business context · goals · policies · authorised knowledge","AVAIL","Memory and knowledge store with provenance"),
("2","AI Orchestration Layer","Instruction interpretation · planning · task decomposition · tool selection","AVAIL","Goal understanding, planning, plan DAGs"),
("3","Agent and Workflow Layer","Specialised agents · multi-step workflows · recurring processes","AVAIL","agent framework; workflows and schedules"),
("4","Execution Layer","Registered tools · connector execution · result verification","AVAIL","Single execution kernel"),
("5","Integration Layer","External APIs · third-party applications · business software","DEV","6 connectors built; live validation in progress")]
y=110
for i,(n,name,desc,st,note) in enumerate(layers):
    s+=box(40,y,700,92,P)+t(62,y+36,n,26,C,300)+t(100,y+34,name,17,W,600)+t(100,y+58,desc,12.5,G,400)+(t(100,y+78,"In development: "+note,11,"#7CB4FF",500) if st=="DEV" else t(100,y+78,"Implemented foundation: "+note,11,GR,500))
    if i<4: s+=f'<line x1="390" y1="{y+92}" x2="390" y2="{y+112-20+8}" stroke="{G}" stroke-width="1.2" marker-end="url(#ar)"/>'
    y+=112
# governance bar
s+=box(770,110,190,540,"#1a1013",C,False,12,1.5)
s+=t(865,142,"6",26,C,300,"middle")+t(865,172,"GOVERNANCE",14,C,700,"middle",1.5)+t(865,192,"AND CONTROL",14,C,700,"middle",1.5)
items=["Permissions","Approval policies","Autonomy limits","Workspace isolation","Audit trail"]
for i,it in enumerate(items):
    s+=box(785,215+i*52,160,38,P,B,False,8)+t(865,239+i*52,it,12.5,W,500,"middle")
s+=t(865,500,"Cross-cutting boundary:",11,G,500,"middle")+t(865,516,"every action passes",11,G,500,"middle")+t(865,532,"through it. It is not",11,G,500,"middle")+t(865,548,"an AI agent and the AI",11,G,500,"middle")+t(865,564,"cannot switch it off.",11,G,500,"middle")
for yy in (156,268,380,492): s+=f'<line x1="740" y1="{yy+0}" x2="770" y2="{yy}" stroke="{C}" stroke-width="1.2" stroke-dasharray="3 3"/>'
open(out+"/architecture.svg","w").write(s+end())

# 2 AGENTS
s=head(1000,900)
s+=t(40,48,"AI AGENT ECOSYSTEM",12,C,600,ls=2)+t(40,78,"Specialised agents, one orchestrator, one execution boundary",24,W,600)
cx,cy=500,465
s+=f'<ellipse cx="{cx}" cy="{cy}" rx="335" ry="315" fill="none" stroke="{C}" stroke-width="1.4" stroke-dasharray="6 5"/>'
s+=t(cx,cy+388,"SHARED EXECUTION BOUNDARY · permissions · approvals · audit",10.5,C,600,"middle",1.2)
s+=box(cx-118,cy-48,236,96,"#1a1013",C,False,14,1.5)+t(cx,cy-8,"ORCHESTRATOR",15,W,700,"middle",1.5)+t(cx,cy+16,"plans · assigns · coordinates",11.5,G,400,"middle")
ag=[("Operations Agent","D","Attention digest, task coordination"),("Business Insight Agent","D","Reports, weekly changes, briefings"),
("Sales Agent","P","Pipeline and follow-up workflows"),("Marketing Agent","P","Campaign and SEO workflows"),
("Customer Management Agent","P","Support and onboarding flows"),("Executive Intelligence Agent","P","Management summaries"),
("Administrative Agent","P","Documents, reminders, admin"),("Workflow Coordination Agent","P","Cross-team process hand-offs")]
import math
for i,(n,pl,d) in enumerate(ag):
    a=-math.pi/2+i*2*math.pi/8
    x=cx+335*math.cos(a);y=cy+315*math.sin(a)
    s+=f'<line x1="{cx+118*math.cos(a)}" y1="{cy+50*math.sin(a)}" x2="{x}" y2="{y}" stroke="{G}" stroke-width="1" opacity=".5"/>'
    bw,bh=276,80
    s+=box(x-bw/2,y-bh/2,bw,bh,P,AM if pl=="P" else "#7CB4FF",pl=="P",10)+t(x,y-14,n,14,W,600,"middle")+t(x,y+6,d,12,G,400,"middle")+tag(x-{"P":35,"D":59}[pl],y+18,pl)
open(out+"/agents.svg","w").write(s+end())

# 3 INTEGRATIONS
s=head(1000,640)
s+=t(40,48,"INTEGRATION ECOSYSTEM",12,C,600,ls=2)+t(40,78,"One operating layer above the software you already use",24,W,600)
cx,cy=500,370
s+=box(cx-120,cy-60,240,120,"#1a1013",C,False,16,1.6)+t(cx,cy-12,"ACEDEN AI OS",18,W,700,"middle",1)+t(cx,cy+14,"independent operating layer",11.5,G,400,"middle")+t(cx,cy+36,"connectors · kernel · governance",10.5,C,500,"middle")
ver=[("Gmail","Email","read · draft · send*"),("Google Calendar","Calendar","read · create meeting*"),("HubSpot","CRM","read · create lead*"),("Slack","Team chat","public channels · post*"),("Asana","Projects","read"),("Aceden software","Business app","read tasks")]
for i,(n,c,d) in enumerate(ver):
    left=i<3;row=i%3
    x=30 if left else 680; y=120+row*140
    s+=box(x,y,290,116,P,"#7CB4FF")+t(x+18,y+30,n,15,W,600)+t(x+18,y+50,c,11.5,G,400)+t(x+18,y+74,d,11,W,500)+tag(x+18,y+90,"D")
    ex=x+290 if left else x; tx=cx-120 if left else cx+120
    s+=f'<line x1="{ex}" y1="{y+45}" x2="{tx}" y2="{cy+(row-1)*22}" stroke="{G}" stroke-width="1" opacity=".6"/>'
pl=["Accounting","E-commerce","Marketing apps","Internal databases","Custom software"]
s+=t(500,545,"PLANNED CATEGORIES",10.5,AM,600,"middle",1.5)
for i,n in enumerate(pl):
    x=40+i*185
    s+=box(x,560,165,46,P,AM,True,8)+t(x+82,588,n,12,W,500,"middle")
    s+=f'<line x1="{x+82}" y1="560" x2="{cx}" y2="{cy+60}" stroke="{AM}" stroke-width=".8" opacity=".35" stroke-dasharray="3 4"/>'
open(out+"/integrations.svg","w").write(s+end())

# 4 WORKFLOW
s=head(1000,820)
s+=t(40,48,"HOW ACEDEN WORKS",12,C,600,ls=2)+t(40,78,"The controlled execution loop",24,W,600)
st=[("Goal","A user states a goal","u"),("Interpret","AI interprets the instruction","a"),("Plan","A plan is prepared","a"),("Check","Tools and permissions checked","g"),("Policy","Workspace policy and autonomy rules applied","g"),
("Approve","Human approval when required","h"),("Execute","Authorised actions via connectors","k"),("Verify","Results verified","k"),("Record","Activity written to the audit trail","g"),("Report","Outcome returned to the user","u")]
col={"u":W,"a":C,"g":G,"h":AM,"k":GR}
for i,(n,d,k) in enumerate(st):
    r=i//5;c=i%5;x=40+c*188;y=120+r*190
    s+=box(x,y,164,150,P,B)+f'<rect x="{x}" y="{y}" width="164" height="4" rx="2" fill="{col[k]}"/>'
    s+=t(x+16,y+38,f"{i+1:02d}",22,col[k],300)+t(x+16,y+66,n,15,W,600)
    s+=wrap(x+16,y+92,d,17,11,G,17)
    if c<4: s+=f'<line x1="{x+164}" y1="{y+60}" x2="{x+188}" y2="{y+60}" stroke="{G}" stroke-width="1.2" marker-end="url(#ar)"/>'
s+=f'<path d="M 878 270 L 878 295 L 122 295 L 122 318" fill="none" stroke="{G}" stroke-width="1.2" marker-end="url(#ar)"/>'
# legend + example
s+=box(40,510,920,250,P2,B)+t(62,540,"ILLUSTRATIVE WORKFLOW",10.5,C,600,ls=1.5)+tag(330,528,"D")+t(62,568,"“Prepare a report of this week’s sales opportunities and identify which require attention.”",15,W,500)
steps=[("Read-only","Would read CRM opportunities and related context through registered read-only tools",GR),("Organise","Would rank qualified opportunities and flag those needing attention, using fixed rules",C),("Return","Would deliver a readable report, with every read recorded in the audit trail",W)]
for i,(a,b,cc) in enumerate(steps):
    x=62+i*295
    s+=t(x,606,a.upper(),10.5,cc,700,ls=1.2)+wrap(x,628,b,38)
s+=t(62,690,"Illustrative only: live CRM access and opportunity ranking are still in development and are not yet available to customers.",11,G,400)+t(62,714,"This workflow needs no approval. Sending an email or posting a message would pause at step 06 for a person to approve.",11,G,400)
s+=t(40,790,"■",12,GR)+t(56,790,"Read-only / autonomous within policy",11,G,400)+t(300,790,"■",12,AM)+t(316,790,"Needs human approval",11,G,400)+t(500,790,"■",12,C)+t(516,790,"AI reasoning (no execution)",11,G,400)
open(out+"/workflow.svg","w").write(s+end())

# 5 AUTONOMY
s=head(1000,570)
s+=t(40,48,"GOVERNANCE",12,C,600,ls=2)+t(40,78,"Five autonomy levels. Explicit, bounded, owner-controlled.",24,W,600)
lv=[("1","Observe","The AI reads and reports. Nothing is changed."),("2","Recommend","The AI suggests actions for a person to take."),("3","Prepare","The AI prepares actions; people approve them. Default level."),("4","Execute low-risk","Only tools on an explicit allowlist run unattended, under an execution cap."),("5","Operate within limits","Level 4 plus mandatory guardrails: cap, escalation rule, owner-routed high-risk approvals.")]
for i,(n,nm,d) in enumerate(lv):
    h=70;y=110+i*88;w=500+i*95
    a=0.25+i*0.15
    s+=box(40,y,w,76,P,C if i==4 else B)+f'<rect x="40" y="{y}" width="{w}" height="76" rx="10" fill="{C}" opacity="{0.06+i*0.05}"/>'
    s+=t(60,y+46,n,26,C,300)+t(98,y+28,nm,15,W,600)+wrap(98,y+50,d,int((w-120)/7.6),12,G,16)
open(out+"/autonomy.svg","w").write(s+end())
