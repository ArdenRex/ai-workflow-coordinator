import re,os
D="/home/claude/src/ACEDEN AI OS/company-profile/diagrams/"
def svg(n):
    s=open(D+n+".svg").read()
    m=re.search(r'viewBox="0 0 (\d+) (\d+)"',s);w,h=int(m.group(1)),int(m.group(2))
    bot=55 if w==1000 and h==720 else 0
    vx,vw=(20,920) if (w==1000 and h==570) else (0,w)
    s=s.replace(m.group(0),f'viewBox="{vx} 95 {vw} {h-95-bot-(25 if h==570 else 0)}"',1)
    s=re.sub(r'<text[^>]*font-size="12"[^>]*fill="#FF5A4E"[^>]*>(SYSTEM ARCHITECTURE|AI AGENT ECOSYSTEM|INTEGRATION ECOSYSTEM|HOW ACEDEN WORKS|GOVERNANCE)</text>','',s,count=1)
    s=re.sub(r'<text[^>]*font-size="24"[^>]*>[^<]*</text>','',s,count=1)
    return re.sub(r'width="\d+" height="\d+"','width="100%"',s,count=1)
ICONS={'shield': '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>', 'lock': '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/>', 'key': '<circle cx="8" cy="15" r="4"/><path d="M10.8 12.2L20 3M16 7l3 3"/>', 'users': '<path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.9M16 3.1a4 4 0 010 7.8"/>', 'check': '<path d="M22 11.1V12a10 10 0 11-5.9-9.1"/><path d="M22 4L12 14l-3-3"/>', 'list': '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>', 'download': '<path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><path d="M7 10l5 5 5-5M12 15V3"/>', 'activity': '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>', 'layers': '<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>', 'link': '<path d="M10 13a5 5 0 007.5.5l3-3a5 5 0 00-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 00-7.5-.5l-3 3a5 5 0 007 7l1.7-1.7"/>', 'target': '<circle cx="12" cy="12" r="10"/><circle cx="12" cy="12" r="6"/><circle cx="12" cy="12" r="2"/>', 'globe': '<circle cx="12" cy="12" r="10"/><path d="M2 12h20M12 2a15 15 0 010 20 15 15 0 010-20z"/>', 'clock': '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>', 'zap': '<path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>', 'briefcase': '<rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 21V5a2 2 0 00-2-2h-4a2 2 0 00-2 2v16"/>', 'eye': '<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8S1 12 1 12z"/><circle cx="12" cy="12" r="3"/>', 'cart': '<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.7 13.4a2 2 0 002 1.6h9.7a2 2 0 002-1.6L23 6H6"/>', 'book': '<path d="M4 19.5A2.5 2.5 0 016.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z"/>', 'truck': '<rect x="1" y="3" width="15" height="13"/><path d="M16 8h4l3 3v5h-7V8z"/><circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="18.5" r="2.5"/>', 'tool': '<path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.8-3.8a6 6 0 01-7.9 7.9l-6.9 6.9a2.1 2.1 0 01-3-3l6.9-6.9a6 6 0 017.9-7.9l-3.8 3.8z"/>', 'code': '<path d="M16 18l6-6-6-6M8 6l-6 6 6 6"/>', 'dollar': '<path d="M12 1v22M17 5H9.5a3.5 3.5 0 000 7h5a3.5 3.5 0 010 7H6"/>', 'calendar': '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>', 'trend': '<path d="M23 6l-9.5 9.5-5-5L1 18"/><path d="M17 6h6v6"/>'}
M={'Why it exists': 'target', 'How it differs': 'layers', 'Independent by design': 'link', 'Intended customers': 'users', 'Independent': 'link', 'Controlled': 'shield', 'Transparent': 'eye', 'Implemented foundation': 'check', 'Intended direction': 'trend', 'One execution boundary': 'shield', 'Fail closed': 'lock', 'Independent core': 'link', 'Starter agents': 'users', 'In development': 'clock', 'Where things stand': 'check', 'Illustrative roadmap': 'trend', 'Scoped tool access': 'key', 'Hard budgets': 'clock', 'Pause for people': 'users', 'Sales and Revenue': 'trend', 'Marketing and Growth': 'target', 'Operations and Production': 'layers', 'Customer Management': 'users', 'Business Intelligence': 'activity', 'Finance and Administration': 'briefcase', 'Connector architecture': 'link', 'Secure access': 'lock', 'Extensible': 'layers', 'Read-only': 'eye', 'Needs approval': 'check', 'Autonomous within limits': 'zap', 'What the audit trail records': 'list', 'Isolation and access': 'shield', 'Credentials': 'key', 'Authentication': 'lock', 'Human approvals': 'check', 'Audit trail': 'list', 'Data rights': 'download', 'Monitoring': 'activity', 'AI usage limits': 'clock', 'Backup and recovery': 'download', 'Technology and software': 'code', 'Professional services': 'briefcase', 'Manufacturing': 'tool', 'E-commerce and retail': 'cart', 'Marketing agencies': 'target', 'Logistics': 'truck', 'Construction and engineering': 'layers', 'Healthcare administration': 'activity', 'Education and training': 'book', 'Financial and business services': 'dollar', 'Attention digests': 'eye', 'Weekly changes': 'activity', 'Meeting briefings': 'calendar', 'Executives': 'briefcase', 'Operations teams': 'layers', 'IT and security': 'shield', 'Security': 'shield', 'Usability': 'users', 'Extensibility': 'layers', 'Responsible AI': 'check', 'Where we stand': 'globe'}
def icons(h):
    def f(m):
        k=m.group(2)
        n=M.get(k)
        if not n: return m.group(0)
        return m.group(1)+'<svg viewBox="0 0 24 24" class="ic">'+ICONS[n]+'</svg>'+k
    return re.sub(r'(<h3[^>]*>)([^<]+?)(?=<|$)',lambda m:f(m) if False else (m.group(1)+'<svg viewBox="0 0 24 24" class="ic">'+ICONS[M[m.group(2).strip()]]+'</svg>'+m.group(2) if m.group(2).strip() in M else m.group(0)),h)
A='<span class="tg a">AVAILABLE NOW</span>';P='<span class="tg p">PLANNED</span>';DV='<span class="tg d">IN DEVELOPMENT</span>'
css="""
@page{size:A4;margin:0}
:root{--bg:#0B0B0D;--p:#141418;--b:#2A2A31;--c:#FF5A4E;--w:#F4EFE8;--g:#8E8E98;--gr:#4ADE80;--am:#F5B84B}
*{box-sizing:border-box;margin:0;padding:0}
body{background:#000;font-family:Inter,'Helvetica Neue',Arial,sans-serif;color:var(--w);-webkit-print-color-adjust:exact;print-color-adjust:exact}
.pg{width:210mm;height:297mm;background:var(--bg);position:relative;overflow:hidden;page-break-after:always;padding:22mm 16mm 18mm}
.hd{position:absolute;top:9mm;left:16mm;right:16mm;display:flex;justify-content:space-between;font-size:7.5pt;letter-spacing:.18em;color:var(--g);border-bottom:1px solid var(--b);padding-bottom:3mm}
.hd b{color:var(--c);font-weight:600}
.ft{position:absolute;bottom:8mm;left:16mm;right:16mm;display:flex;justify-content:space-between;font-size:7pt;color:var(--g)}
.eb{font-size:8pt;letter-spacing:.22em;color:var(--c);font-weight:600;text-transform:uppercase;margin-bottom:3mm}
h1{font-size:25pt;font-weight:600;line-height:1.15;letter-spacing:-.01em;margin-bottom:5mm}
h2{font-size:12.5pt;font-weight:600;margin-bottom:2mm}
p{font-size:9.6pt;line-height:1.55;color:#C9C5BE;margin-bottom:3mm}
.s{color:var(--g);font-size:8.6pt;line-height:1.5}
.card{background:var(--p);border:1px solid var(--b);border-radius:3mm;padding:5mm}
.grid{display:grid;gap:4mm}.g2{grid-template-columns:1fr 1fr}.g3{grid-template-columns:1fr 1fr 1fr}
.card h3{font-size:10.5pt;font-weight:600;margin-bottom:1.5mm}
.card p,.card li{font-size:8.6pt;line-height:1.5;color:#B9B5AE;margin-bottom:1.5mm}
ul{list-style:none}li{padding-left:3.5mm;position:relative}li:before{content:"";position:absolute;left:0;top:1.9mm;width:1.4mm;height:1.4mm;border-radius:50%;background:var(--c)}
.tg{font-size:5.8pt;letter-spacing:.1em;font-weight:700;border:1px solid;border-radius:5mm;padding:.3mm 1.8mm;margin-left:1.5mm;white-space:nowrap;vertical-align:1px}
.tg.a{color:var(--gr)}.tg.p{color:var(--am)}.tg.d{color:#7CB4FF}
.cr{border-color:#5a2824;background:#1a1013}
.big{font-size:12pt;font-weight:600;color:var(--c);letter-spacing:.04em;line-height:1.35}
table{width:100%;border-collapse:collapse;font-size:8.4pt}
th{text-align:left;color:var(--c);font-size:7.5pt;letter-spacing:.12em;padding:2.5mm;border-bottom:1px solid var(--c)}
td{padding:3.6mm 2.5mm;border-bottom:1px solid var(--b);color:#C9C5BE;vertical-align:top;line-height:1.45}td:first-child{color:var(--w);font-weight:600}
.dg{margin:6mm 0}.cap li{display:flex;justify-content:space-between;align-items:flex-start;gap:2mm}.cap li .tg{margin-left:0;flex:none;margin-top:.4mm}.p6 .card{padding:6.5mm 6mm}.p6{gap:5mm}.t3 td{padding:5.2mm 2.5mm}.ic{width:4.6mm;height:4.6mm;stroke:#FF5A4E;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;vertical-align:-1.1mm;margin-right:2mm}.cp td:first-child{white-space:nowrap}.cp td,.cp th{padding:1.7mm 2.5mm}.c3 .card{padding:3.5mm 4mm}.c3 .card p{font-size:8.6pt;line-height:1.5;margin:0}.c3 .card h3{font-size:9.5pt}.note{border-left:2px solid var(--c);padding-left:4mm;margin:3mm 0}
"""
def page(n,sec,body):
    return f'<section class="pg"><div class="hd"><span><b>ACEDEN AI OS</b> &nbsp;·&nbsp; {sec.upper()}</span><span>COMPANY PROFILE 2026</span></div>{body}<div class="ft"><span>Aceden Group · acedengroup.com</span><span>{n:02d} / 12</span></div></section>'
pages=[]
# 1 COVER
pages.append(f'''<section class="pg" style="padding:0;background:radial-gradient(ellipse 90% 60% at 80% 0%,#2a1210 0%,#0B0B0D 60%)">
<div style="position:absolute;left:16mm;top:16mm;font-size:9pt;letter-spacing:.3em;font-weight:700"><span style="color:var(--c)">■</span>&nbsp; ACEDEN</div>
<div style="position:absolute;right:16mm;top:16mm;font-size:8pt;letter-spacing:.2em;color:var(--g)">COMPANY PROFILE 2026</div>
<div style="position:absolute;left:16mm;right:16mm;top:62mm">
<div class="eb">The Independent AI Operating System for Business</div>
<div style="font-size:50pt;font-weight:700;letter-spacing:-.02em;line-height:1">ACEDEN<br><span style="color:var(--c)">AI OS</span></div>
<div style="height:1px;background:var(--c);width:30mm;margin:9mm 0"></div>
<div style="font-size:21pt;font-weight:500;line-height:1.28;max-width:150mm">Give your business an AI that acts — and always asks first when it matters.</div>
<p style="margin-top:7mm;font-size:11pt;max-width:140mm;color:var(--g)">Connect the software you already use. Give the AI a goal. Approve what matters. See everything it did.</p><p style="margin-top:9mm;font-size:10pt;max-width:140mm;color:#C9C5BE;line-height:1.6">An independent operating layer that connects your existing business software, plans work from your goals, and carries it out only within your permissions, approvals and audit trail.</p><p style="margin-top:4mm;font-size:8pt;letter-spacing:.14em;color:var(--c)">BUILT AND TESTED AGAINST MOCK SYSTEMS · PRE-LAUNCH</p></div>
<div style="position:absolute;left:16mm;right:16mm;bottom:30mm" class="grid g3">
<div class="card"><div class="eb" style="margin:0 0 2mm">01</div><h3>Independent</h3><p>Independent intelligence above existing business systems.</p></div>
<div class="card"><div class="eb" style="margin:0 0 2mm">02</div><h3>Controlled</h3><p>Controlled execution through permissions and approvals.</p></div>
<div class="card"><div class="eb" style="margin:0 0 2mm">03</div><h3>Transparent</h3><p>Transparent operations with complete activity records.</p></div></div>
<div class="ft" style="left:16mm;right:16mm"><span>Aceden Group · acedengroup.com</span><span>01 / 12</span></div></section>''')
# 2 ABOUT
pages.append(page(2,"About Aceden",f'''<div class="eb">About ACEDEN</div><h1>An operating layer for business, not another application.</h1>
<p>ACEDEN AI OS is an independent AI business operating system developed by Aceden Group. It sits as an intelligent layer above the software a business already runs, connects to it through supported integrations, understands the context it is authorised to see, and carries out permitted work under human control.</p>
<div class="grid g2" style="margin:5mm 0">
<div class="card"><h3>Why it exists</h3><p>Businesses run on many tools, and the work between them — chasing updates, compiling reports, preparing follow-ups — is done by people. AI assistants answer questions but rarely act under controls; rigid automations act but cannot reason about a goal.</p></div>
<div class="card"><h3>How it differs</h3><p>Chat assistants advise and automation tools follow fixed rules. ACEDEN plans from a goal, then executes only through one governed boundary where permissions, approvals and audit always apply.</p></div>
<div class="card"><h3>Independent by design</h3><p>ACEDEN AI OS is a separate product from Aceden's other software. It shares no code or database with it and does not depend on it. Aceden's applications are simply one of the systems it can connect to, through the same external connector approach as any other company's software.</p></div>
<div class="card"><h3>Intended customers</h3><p>Small and mid-sized businesses and enterprise teams that run on several tools and want AI help with coordination without giving up control.</p></div></div>
<div class="card cr" style="margin-bottom:4mm"><div class="eb" style="margin-bottom:2mm">Our mission</div><p style="color:var(--w);font-size:10.5pt;margin:0">To develop an intelligent operating environment that helps organisations coordinate business activity, connect their technology, and carry out authorised work with greater efficiency and control.</p></div>
<div class="card" style="margin-bottom:4mm"><div class="eb" style="margin-bottom:2mm">Our vision</div><p style="color:var(--w);font-size:10.5pt;margin:0">A globally accessible AI business operating system able to coordinate the many functions, systems and workflows that modern organisations depend on.</p></div>
<div class="eb" style="margin-top:6mm">Our philosophy</div>
<div style="display:flex;gap:3mm;font-size:13pt;font-weight:600;flex-wrap:wrap"><span>Independent.</span><span>Intelligent.</span><span style="color:var(--c)">Controlled.</span><span>Connected.</span><span>Auditable.</span></div>'''))
# 3 PROBLEM
pages.append(page(3,"Problem and approach",f'''<div class="eb">The problem and our approach</div><h1>Work is spread across tools. Coordination still falls to people.</h1>
<div class="grid g2" style="margin-bottom:7mm"><div class="card" style="padding:7mm"><ul><li>Fragmented business software</li><li>Information spread across platforms</li><li>Repetitive administrative work</li><li>Disconnected workflows</li></ul></div>
<div class="card" style="padding:7mm"><ul><li>Limited coordination between teams</li><li>Manual follow-ups and reporting</li><li>No single operational picture</li><li>AI that answers, but cannot act under control</li></ul></div></div>
<div class="card cr" style="padding:7mm;margin-bottom:5mm"><div class="big">ONE INTELLIGENT OPERATING LAYER ABOVE YOUR EXISTING BUSINESS INFRASTRUCTURE.</div><p style="margin:3mm 0 0">Teams keep the tools they know. ACEDEN connects them, understands authorised context and coordinates work across them, so businesses do not have to migrate everything into one application.</p></div>
<h2>Where ACEDEN fits</h2><p class="s" style="margin-bottom:3mm">A comparison of roles, not a ranking. Many products below also add AI features; ACEDEN focuses on the governed, cross-system layer.</p>
<table class="t3"><tr><th>CATEGORY</th><th>PRIMARY ROLE</th><th>ACEDEN'S DIFFERENCE</th></tr>
<tr><td>Traditional SaaS</td><td>System of record for one function</td><td>Works across systems rather than inside one</td></tr>
<tr><td>Chatbots</td><td>Conversation and answers</td><td>Plans and executes approved actions, with records</td></tr>
<tr><td>Basic workflow automation</td><td>Fixed triggers and rules</td><td>Starts from a goal; adds reasoning plus approvals</td></tr>
<tr><td>Individual AI assistants</td><td>Help one person with their tasks</td><td>Workspace-wide roles, policy and shared audit</td></tr>
<tr><td>CRM and project tools</td><td>Manage their own domain data</td><td>Connects to them; does not replace them</td></tr></table>'''))
# 4 ARCH
pages.append(page(4,"System architecture",f'''<div class="eb">System architecture</div><h1>Six layers. One governed execution boundary.</h1>
<div class="dg" style="width:100%;margin:3mm auto">{svg("architecture")}</div>
<div class="card" style="padding:3.5mm 5mm;margin-bottom:4mm"><p style="margin:0;font-size:8.2pt"><b style="color:var(--w)">Status key.</b> {A} implemented in the platform, according to the development documentation. {DV} implemented foundations or functionality awaiting further validation, integration testing or completion. {P} future capability and intended direction, not currently available.</p></div>
<div class="grid g3 c3"><div class="card"><h3>Implemented foundation {A}</h3><p>Memory and knowledge with provenance; goal understanding, planning and plan orchestration; workflows, events and schedules; a single execution kernel; permissions, approvals, autonomy policy, workspace isolation and audit.</p></div>
<div class="card"><h3>In development {DV}</h3><p>The two starter agents and six connectors are implemented and tested against mock systems and a scripted model. Live-service and production-model validation remain in progress.</p></div>
<div class="card"><h3>Intended direction {P}</h3><p>A broader catalogue of specialised agents and more connector families. Governance stays a control boundary over execution, never an unrestricted AI agent.</p></div>
</div><div class="grid g3 c3" style="margin-top:4mm">
<div class="card"><h3>One execution boundary</h3><p>All tool execution passes through the execution kernel, as checked by a static test. Agents and plans cannot call connectors directly.</p></div>
<div class="card"><h3>Fail closed</h3><p>Missing permissions, unclear policy or invalid arguments result in a refusal, never a quiet fallback.</p></div>
<div class="card"><h3>Independent core</h3><p>The core imports no specific connector, not even Aceden's, so no connected system is part of the foundation.</p></div></div>'''))
# 5 AGENTS
pages.append(page(5,"AI agents",f'''<div class="eb">AI agents and intelligence ecosystem</div><h1>Specialised agents under central orchestration.</h1>
<div class="dg" style="width:90%;margin:2mm auto">{svg("agents")}</div>
<div class="grid g2"><div class="card"><h3>Starter agents {DV}</h3><p><b style="color:var(--w)">Operations Agent</b> — read-only; surfaces what needs attention across calendar, projects, CRM and email.</p><p><b style="color:var(--w)">Business Insight Agent</b> — read-only; reports, weekly changes and meeting briefings.</p><p style="margin:0">Two starter agents are implemented and tested against mock systems and a scripted model. Live-service and production-model validation remain in progress. Neither agent is production-ready.</p></div>
<div class="card"><h3>Illustrative roadmap {P}</h3><p>Sales, Marketing, Customer Management, Executive Intelligence, Administrative and Workflow Coordination agents, each with a narrow responsibility, limited tool access and the same approval rules. None is presented as production-ready.</p></div>
</div><div class="grid g3 c3" style="margin-top:4mm">
<div class="card"><h3>Scoped tool access</h3><p>Each agent declares which tools it may use; patterns that grant platform permissions are rejected.</p></div>
<div class="card"><h3>Hard budgets</h3><p>Runs carry limits on model calls and time, and stop when a limit is reached.</p></div>
<div class="card"><h3>Pause for people</h3><p>When an action needs approval, the run pauses and resumes only after a person decides.</p></div></div>'''))
# 6 CAPABILITIES
def cat(t,items): return f'<div class="card"><h3>{t}</h3><ul class="cap">'+"".join(f"<li>{i}</li>" for i in items)+"</ul></div>"
pages.append(page(6,"Business capabilities",f'''<div class="eb">Business capabilities</div><h1>The business functions ACEDEN is designed to support.</h1>
<p class="s" style="margin-bottom:4mm">Tags follow the status key on page 4. Where integrations support it, ACEDEN coordinates authorised work across a company's own accounting, ERP and operational systems. It does not replace them.</p>
<div class="grid g2 p6">
{cat("Sales and Revenue",[f"Opportunity review, meeting preparation {DV}",f"Follow-up drafts, with approval {DV}",f"Lead discovery, pipeline reporting {P}"])}
{cat("Marketing and Growth",[f"Research, content planning {P}",f"Campaigns, SEO workflows {P}",f"Distribution, performance reporting {P}"])}
{cat("Operations and Production",[f"Attention digest, task coordination {DV}",f"Recurring scheduled workflows {A}",f"Process monitoring, production reporting {P}"])}
{cat("Customer Management",[f"Customer communication drafts {DV}",f"Support and onboarding workflows {P}",f"Retention workflows {P}"])}
{cat("Business Intelligence",[f"Management summaries, weekly changes {DV}",f"Qualified opportunity ranking {DV}",f"Decision support, deeper analysis {P}"])}
{cat("Finance and Administration",[f"Reminders and document coordination {P}",f"Financial information processing {P}",f"Administrative workflows {P}"])}
</div>
<div class="card cr" style="margin-top:5mm"><h3>Where things stand</h3><p style="margin:0">Four read-only business capabilities (attention digest, qualified opportunities, weekly changes, meeting briefings) and approval-gated email, calendar, CRM and chat actions are built and tested against mock systems; live validation is in progress {DV}. Recurring scheduled workflows run on the platform itself {A}. Broader coverage is the product direction {P}.</p></div>'''))
# 7 INTEGRATIONS
pages.append(page(7,"Integrations",f'''<div class="eb">Integrations and connectivity</div><h1>Connect, don't replace.</h1>
<div class="dg" style="width:92%;margin:4mm auto">{svg("integrations")}</div>
<div class="grid g3">
<div class="card"><h3>Connector architecture</h3><p>A shared connector kit with external API access, bounded calls, untrusted-text cleaning and connection health checks.</p></div>
<div class="card"><h3>Secure access</h3><p>Workspace-specific credentials, encrypted at rest. OAuth sign-in where supported. Tools exposed only within granted permissions.</p></div>
<div class="card"><h3>Extensible</h3><p>New systems join through the same connector pattern: email, calendars, CRM, projects, chat, marketing, accounting, e-commerce, databases and custom software {P}.</p></div></div>
<div class="note" style="margin-top:5mm"><p class="s" style="margin:0">Six connectors are built and tested against mock systems only; none has yet been validated against a live service {DV}. Not every application is supported. Starred actions in the diagram are write operations: granted separately from read access, opt-in per connection and approval-gated under workspace policy.</p>
<h2 style="margin-top:4mm">Built connectors in detail {DV}</h2>
<table class="cp"><tr><th>SYSTEM</th><th>READ ACCESS · READ SCOPES</th><th>WRITE ACCESS · OPT-IN, APPROVAL-GATED</th></tr>
<tr><td>Gmail</td><td>Mail, read-only scope</td><td>Create draft, send email</td></tr>
<tr><td>Google Calendar</td><td>Events</td><td>Create meeting</td></tr>
<tr><td>HubSpot</td><td>Leads</td><td>Create lead</td></tr>
<tr><td>Slack</td><td>Public channels only</td><td>Post message</td></tr>
<tr><td>Asana</td><td>Tasks, one configured workspace</td><td>None</td></tr>
<tr><td>Aceden software</td><td>Tasks</td><td>None</td></tr></table></div>'''))
# 8 HOW
pages.append(page(8,"How ACEDEN works",f'''<div class="eb">How ACEDEN works</div><h1>A controlled loop from goal to recorded outcome.</h1>
<div class="dg">{svg("workflow")}</div>
<div class="grid g3">
<div class="card"><h3 style="color:var(--gr)">Read-only</h3><p>Gathering authorised information and preparing reports. Runs within policy and is recorded.</p></div>
<div class="card"><h3 style="color:var(--am)">Needs approval</h3><p>Sending email, posting messages, creating records. A person approves each action before it runs.</p></div>
<div class="card"><h3 style="color:var(--c)">Autonomous within limits</h3><p>Only tools on an explicit allowlist, under an execution cap, at higher autonomy levels.</p></div>
</div><div class="card" style="margin-top:5mm"><h3>What the audit trail records</h3><p style="margin:0">The proposed plan, each approval request and its decision, each execution and its result, and who acted. Secret-like fields are redacted before storage, and workspace admins can export the trail by date range.</p></div>'''))
# 9 SECURITY
pages.append(page(9,"Security and trust",f'''<div class="eb">Security, governance and trust</div><h1>Control is built into the execution path.</h1>
<div class="grid g3" style="margin-bottom:4mm">
<div class="card"><h3>Isolation and access</h3><p>Isolation enforced in the application and verified by cross-company tests; role-based permissions; request limits.</p></div>
<div class="card"><h3>Credentials</h3><p>Credentials are encrypted at rest with AES-256-GCM, as documented, with controlled access, rotation and revocation. Secrets are never returned in responses.</p></div>
<div class="card"><h3>Authentication</h3><p>Sign-in throttling, token revocation, optional authenticator-app two-factor with backup codes, and email-confirmed sensitive actions when email is configured.</p></div>
<div class="card"><h3>Human approvals</h3><p>Input-bound approvals; no self- or agent-approval; expiry; optional owner-only routing for chosen risk levels.</p></div>
<div class="card"><h3>Audit trail</h3><p>Audit trail of plans, approvals and executions with secret fields redacted, exportable by date range.</p></div>
<div class="card"><h3>Data rights</h3><p>Personal data export, account anonymisation, and owner workspace export and hard deletion. Safe errors never echo input.</p></div></div>
<div class="dg" style="width:84%;margin:2mm auto">{svg("autonomy")}</div>
<h2 style="margin-top:2mm">Operational controls</h2><div class="grid g3" style="margin-bottom:4mm"><div class="card"><h3>Monitoring</h3><p>Execution summary, health checks, latency and alert rules on an operations dashboard. Alerts are not yet delivered by email.</p></div><div class="card"><h3>AI usage limits</h3><p>Token counting, workspace and operator caps that stop calls before they are made.</p></div><div class="card"><h3>Backup and recovery</h3><p>A SQLite backup and restore tool and a documented PostgreSQL procedure. A recovery drill is still to be run.</p></div></div><p class="s">Implemented and covered by automated tests {A}, except where noted. No regulatory certification or compliance standard is claimed. An independent security review is planned {P}. Autonomy above level 3 needs explicit allowlists and caps set by workspace owners.</p>'''))
# 10 INDUSTRIES
ind=[("Technology and software","Weekly delivery digests from project and chat tools."),("Professional services","Meeting briefs from calendar and CRM before client calls."),("Manufacturing","Cross-team status summaries from operations tools."),("E-commerce and retail","Follow-up and order-issue summaries across tools."),("Marketing agencies","Campaign reporting and client updates."),("Logistics","Exception digests for delayed or stalled items."),("Construction and engineering","Task and schedule follow-ups through project tools."),("Healthcare administration","Scheduling and admin coordination; not for clinical or health-data use."),("Education and training","Calendar and communication coordination."),("Financial and business services","Reminders and reports; specialist finance systems stay in place.")]
pages.append(page(10,"Industries",f'''<div class="eb">Industries and applications · illustrative</div><h1>One operating layer, many kinds of business.</h1>
<div class="grid g2">'''+"".join(f'<div class="card" style="padding:6.2mm 5mm"><h3>{a}</h3><p style="margin:0">{b}</p></div>' for a,b in ind)+f'''</div>
<div class="note" style="margin-top:5mm"><p class="s" style="margin:0">Illustrative examples. Actual functionality depends on integrations, permissions, industry requirements and available capabilities. ACEDEN AI OS is not certified or validated for regulated-industry use.</p></div>
<h2 style="margin-top:7mm">Common building blocks across sectors</h2><div class="grid g3 c3"><div class="card"><h3>Attention digests</h3><p>What needs a person's attention across calendar, projects, CRM and email.</p></div><div class="card"><h3>Weekly changes</h3><p>A plain summary of what moved this week across connected tools.</p></div><div class="card"><h3>Meeting briefings</h3><p>Tomorrow's meetings with related CRM context, prepared in advance.</p></div></div>'''))
# 11 VALUE
pages.append(page(11,"Business value",f'''<div class="eb">Business value and differentiation</div><h1>Designed for coordination, with control.</h1>
<div class="grid g3" style="margin-bottom:5mm">
<div class="card"><ul><li>Less repetitive coordination</li><li>More connected workflows</li><li>Faster access to authorised information</li></ul></div>
<div class="card"><ul><li>Clearer operational visibility</li><li>Central control of AI activity</li><li>Less tool fragmentation</li></ul></div>
<div class="card"><ul><li>More consistent workflows</li><li>Scalable team coordination</li><li>Configurable autonomy</li></ul></div></div>
<table><tr><th></th><th>TRADITIONAL AI ASSISTANT</th><th>TRADITIONAL AUTOMATION</th><th style="color:var(--w)">ACEDEN AI OS</th></tr>
<tr><td>Intended role</td><td>Answer questions, draft content for one person</td><td>Run fixed, predictable processes</td><td>Coordinate goal-driven work across systems</td></tr>
<tr><td>Starting point</td><td>A prompt</td><td>A trigger and rules</td><td>A goal in business context</td></tr>
<tr><td>Taking action</td><td>Usually by the user</td><td>Through configured steps</td><td>Through governed connectors, with approvals</td></tr>
<tr><td>Oversight</td><td>Conversation history</td><td>Run logs</td><td>Policy, autonomy levels, approvals and audit trail</td></tr>
<tr><td>Best when</td><td>Individual productivity</td><td>Stable, repeatable tasks</td><td>Work spanning tools and teams</td></tr></table>
<div class="card cr" style="margin-top:6mm;padding:6mm"><div class="eb" style="margin-bottom:2mm">The ACEDEN approach</div><div class="big" style="font-size:11pt">Independent integration + centralised orchestration + specialised intelligence + controlled execution + auditable operations.</div></div>
<p class="s" style="margin-top:4mm">These are design outcomes, not guarantees. No savings, productivity or revenue figures are claimed; measured results come from real deployments.</p>
<h2 style="margin-top:6mm">Who it serves</h2><div class="grid g3 c3"><div class="card"><h3>Executives</h3><p>A clearer operational picture and AI activity they can inspect.</p></div><div class="card"><h3>Operations teams</h3><p>Less manual chasing and reporting between tools.</p></div><div class="card"><h3>IT and security</h3><p>Permissions, approvals, isolation and an audit trail to review.</p></div></div>'''))
# 12 FUTURE
pages.append(f'''<section class="pg" style="background:radial-gradient(ellipse 90% 55% at 20% 100%,#2a1210 0%,#0B0B0D 60%)"><div class="hd"><span><b>ACEDEN AI OS</b> &nbsp;·&nbsp; ACEDEN GROUP AND THE FUTURE</span><span>COMPANY PROFILE 2026</span></div>
<div class="eb">Aceden Group and the future</div><h1>Intelligent business infrastructure, built independently.</h1>
<p>Aceden Group develops ACEDEN AI OS as independent infrastructure for business: a product that stands on its own and connects to the software companies already use. Our ambition is to make intelligent, governed business infrastructure accessible to organisations internationally. Four commitments shape the work.</p>
<div class="grid g2" style="margin:5mm 0"><div class="card"><h3>Security</h3><p>Isolation, encryption, approvals and audit designed in from the first layer.</p></div><div class="card"><h3>Usability</h3><p>Plain-language screens, guided setup and approvals that people can act on quickly.</p></div><div class="card"><h3>Extensibility</h3><p>A connector pattern and agent framework built to grow with new systems.</p></div><div class="card"><h3>Responsible AI</h3><p>AI that proposes and acts within limits people set, and always leaves a record.</p></div></div>
<div class="card" style="margin-bottom:4mm"><h3>Where we stand</h3><p style="margin:0">The platform has been built and tested against mock systems and a scripted AI model. Live-service validation, deployment checks and an independent security review remain outstanding before launch.</p></div>
<div style="margin-top:20mm"><div class="big" style="font-size:17pt;line-height:1.3;max-width:155mm">THE FUTURE OF BUSINESS OPERATIONS IS INTELLIGENT, CONNECTED AND CONTROLLED.</div></div>
<div style="position:absolute;left:16mm;right:16mm;bottom:26mm;border-top:1px solid var(--b);padding-top:8mm"><div style="font-size:26pt;font-weight:700;letter-spacing:-.01em">ACEDEN <span style="color:var(--c)">AI OS</span></div><p style="font-size:11pt;color:var(--g);margin:2mm 0 6mm">One operating system. Your entire business ecosystem.</p><p style="margin:0;color:var(--w)">acedengroup.com</p></div>
<div class="ft"><span>© 2026 Aceden Group</span><span>12 / 12</span></div></section>''')
open("/home/claude/build/profile.html","w").write(f"<!doctype html><html><head><meta charset=utf-8><title>ACEDEN AI OS Company Profile 2026</title><style>{css}</style></head><body>{icons(''.join(pages))}</body></html>")
