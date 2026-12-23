"""Run with python3 tests/room_paths.py using Playwright and Chromium."""
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread

from playwright.sync_api import sync_playwright


@contextmanager
def app():
    handler = partial(SimpleHTTPRequestHandler, directory=Path(__file__).resolve().parents[1])
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as p:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = p.chromium.launch(executable_path=which("chromium"))
        try:
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.goto(f"http://127.0.0.1:{server.server_port}/app.html")
            yield page
            assert not errors, errors
        finally:
            browser.close()
            server.shutdown()


def select(page, key, value):
    page.locator(f'[data-k="{key}"]').select_option(label=value)
    page.wait_for_function("([k,v])=>document.querySelector('[data-k=\"'+k+'\"]').value===v", arg=[key, value])


def room(page):
    page.evaluate("""() => {
      addSource("Room PC"); addSource(); addDisplay(3); addCamera();
      S.project.name="LU 5873";
      S.audio.mics.push({type:"Ceiling array",qty:1});
      S.displays[0].tx=S.displays[1].tx="HDBaseT";
      S.displays[2].name="Local monitor";
      S.control.screen=true;
      S.conf.farEnd=true;
      routeAll(true); go(1);
    }""")
    select(page, "displays.2.role", "Dedicated PC monitor")
    select(page, "displays.1.scope", "Optional")
    page.evaluate("go(5)")
    select(page, "cameras.0.conn", "SDI")
    page.evaluate("go(6)")
    for i in range(2):
        select(page, f"displays.{i}.controlMode", "RS-232")
    page.evaluate("go(10)")
    select(page, "view.paths", "Matching references")


def test_room(page):
    room(page)
    check = page.evaluate
    assert check("needOuts()===2 && daDisplays()===2 && ctlNeeds().com===2")
    assert check("videoInputs()===2 && needOuts()===2 && roomDisplays().length===2")
    assert check("scopeOf(items().find(it=>it.key==='hdrx'))==='1 base + 1 optional'")
    assert check("items().some(it=>it.role==='Camera-to-USB converter (SDI)')")
    assert check("!pathChecks().some(x=>x.startsWith('[C'))"), check("pathChecks()")
    assert check("LAST_LAYOUT.E.some(e=>e.a==='cap0' && e.b==='s0' && e.ref)")
    assert check("LAST_LAYOUT.E.some(e=>e.a==='s0' && e.b==='d2')")
    assert check("!LAST_LAYOUT.E.some(e=>e.a==='core' && e.b==='d2')")
    assert check("!LAST_PORTS.some(p=>/^d[0-9]/.test(p.dev))")
    assert check("LAST_LAYOUT.E.some(e=>e.b==='d1' && e.l.includes('COM 2'))")
    assert check("LAST_LAYOUT.N.d1.optional && LAST_LAYOUT.N.rx1.optional")
    assert check("document.querySelector('#view').textContent.includes('Connection schedule')")
    assert check("async()=> (await buildPDFBlob()).size>10000")
    assert check("!new DOMParser().parseFromString(exportSVG({print:true}).svg,'image/svg+xml').querySelector('parsererror')")
    assert check("LAST_LAYOUT.E.some(e=>e.a==='htx0' && e.b==='rx0' && e.l==='CAT + RS-232')")
    assert check("camModel(0)==='SDI camera TBD'")
    select(page, "scope.src_pc", "OFE")
    assert check("LAST_LAYOUT.N.s0.title.startsWith('[OFE]')")
    with page.expect_download() as download:
        page.evaluate("exportCSV()")
    import csv
    with open(download.value.path(), newline="") as f:
        rows = list(csv.DictReader(f))
    assert any(row["Scope"]=="OFE" and row["Role"]=="Room PC" for row in rows)
    assert any(row["Scope"]=="1 base + 1 optional" for row in rows)
    page.goto(page.url + "?resume=1")
    check("go(10)")
    assert check("S.scope.src_pc==='OFE' && S.view.paths==='Matching references' && needOuts()===2")
    check("S.picks['cap_'+S.cameras[0].id]=NONE")
    assert check("review().some(x=>x.blocks && x.sub==='Cameras')")
    check("delete S.picks['cap_'+S.cameras[0].id]")
    select(page,"view.mode","Conceptual")
    assert check("LAST_LAYOUT.labels.length===0")
    check("S.conf.avBridge=true; diagram()")
    assert check("!items().some(it=>it.key.startsWith('cap_'))")
    assert check("!pathChecks().some(x=>x.startsWith('[C'))"), check("pathChecks()")
    check("S.conf.avBridge=false; S.cameras[0].target=S.conf.audioHost='Both hosts'; diagram()")
    assert check("items().some(it=>it.key==='hostswitch')")
    assert check("!pathChecks().some(x=>x.startsWith('[C'))"), check("pathChecks()")
    check("S.sources.pop()")
    assert check("review().some(x=>x.blocks && x.sub==='Cameras')")
    check("S.sources=[]")
    assert check("pathChecks().some(x=>x.includes('dedicated room PC'))")


def test_other_routes(page):
    check = page.evaluate
    check("""() => {
        addDisplay(); addSource("Room PC"); routeAll(true);
        for(let i=0;i<10;i++) go(i);
    }""")
    assert check("recommendCore().name==='Direct connection'")
    check("addCamera(); S.cameras[0].conn='HDMI'; S.cameras[0].target='Room video'; diagram()")
    assert check("videoInputs()===2 && LAST_LAYOUT.E.some(e=>e.a==='cam0' && e.b==='core')")
    check("S.cameras[0].target='Guest laptop'; S.cameras[0].conn='USB'; addSource(); routeAll(true)")
    assert check("!pathChecks().some(x=>x.startsWith('[C|Cameras'))")
    check("S.cameras[0].conn='IP / NDI'")
    assert check("pathChecks().some(x=>x.startsWith('[C|Cameras'))")
    check("S.cameras[0].target='Network stream'; S.displays[0].controlMode='IR'; diagram()")
    assert check("ctlNeeds().ir===1 && LAST_LAYOUT.E.some(e=>e.b==='d0' && e.l==='IR 1')")
    assert check("!pathChecks().some(x=>x.startsWith('[C|Cameras'))")
    check("S.control.type='None'")
    assert check("pathChecks().some(x=>x.startsWith('[C|Control'))")


def test_custom_routes(page):
    page.evaluate("addSource('Room PC'); addDisplay(); addExtra(); S.extras[0].role='Lighting button station'; S.extras[0].routes=[{direction:'To custom item',signal:'Control',target:'proc'}]; go(10)")
    assert page.evaluate("signalGraph().E.some(e=>e.a==='proc' && e.b.startsWith('x_') && e.k==='control')")
    assert page.evaluate("document.querySelector('.custom-routes') !== null")


def test_custom_gear_defaults_to_source(page):
    check = page.evaluate
    room = """addSource('Laptop'); addDisplay(); S.audio.speakers='Ceiling'; S.audio._spkSet=true; routeAll(true);"""
    check(room + "addExtra(); S.extras[0].role='Record player'; go(7)")
    x = "x_" + check("S.extras[0].id")
    edges = check("signalGraph().E.map(e=>[e.a,e.b,e.k])")
    for want in ([x, "dspx", "audio"], ["dspx", "amp", "audio"], ["amp", "spk", "audio"]):
        assert want in edges, (want, edges)
    pos = check("(diagram(), Object.fromEntries(Object.entries(LAST_LAYOUT.N).map(([k,n])=>[k,n.x])))")
    assert pos[x] < pos["dspx"] < pos["spk"], pos
    assert check("cableList().some(c=>c.from==='Record player' && /DSP/.test(c.to))")
    assert check("allItems().some(i=>i.key==='phono')")
    assert not check("review().some(r=>/^Custom/.test(r.text))")
    # a person's own choices win over the guess
    check("S.extras[0].fn={audio:false}")
    assert not check(f"signalGraph().E.some(e=>e.a==='{x}')")
    assert check("review().some(r=>/^Custom source isn't connected/.test(r.text) && r.sub==='Custom gear')")
    check("S.extras[0].fn={audio:true}; S.extras[0].flow='dest'")
    assert check(f"signalGraph().E.some(e=>e.a==='dspx' && e.b==='{x}')")
    pos = check("(diagram(), Object.fromEntries(Object.entries(LAST_LAYOUT.N).map(([k,n])=>[k,n.x])))")
    assert pos[x] > pos["dspx"], pos
    # other gear lands where it belongs, and gear the app adds itself stays put
    flow = lambda js: check(f"xFlow({{cat:'Source',routes:[],{js}}})")
    assert flow("role:'Mystery box'") == flow("role:'Nintendo Switch'") == "source"
    assert flow("role:'Subwoofer'") == flow("role:'Projector'") == "dest"
    assert flow("role:'Network switch'") == flow("role:'Extender',fix:'usbext:a'") == "mid"
    # typing the name in the form updates the ticks
    check("S.extras=[]; addExtra(); go(7)")
    page.fill("[data-k='extras.0.role']", "Turntable")
    page.press("[data-k='extras.0.role']", "Tab")
    page.wait_for_function("document.querySelector(\"[data-k='extras.0.fn.audio']\").checked")
    page.select_option("[data-k='extras.0.flow']", "dest")
    assert check("S.extras[0].flow") == "dest"


def test_soundbar_is_wired(page):
    check = page.evaluate
    check("addSource('Laptop'); addSource('Room PC'); addDisplay(); S.audio.speakers='Soundbar'; S.audio._spkSet=true; routeAll(true); addExtra(); S.extras[0].role='Record player'; go(10)")
    edges = check("signalGraph().E.map(e=>[e.a,e.b,e.k,e.l])")
    assert ["dspx", "spk", "audio", "analog"] in edges, edges
    assert not any("amp" in e[:2] for e in edges), edges
    assert check("allItems().some(i=>i.key==='sbar' && +i.qty===1)")
    rows = check("cableList().filter(c=>c.to==='Soundbar').map(c=>[c.type,c.from,c.qty])")
    assert rows == [["Shielded audio (mic / line)", "DSP", 1]], rows
    assert not check("review().some(r=>/^Custom audio gear|no path from|No presentation audio/.test(r.text))")
    # without a DSP it is still fed, once
    check("S.extras=[]; S.audio.dsp='Not needed'; go(10)")
    assert check("signalGraph().E.filter(e=>e.b==='spk' && e.k==='audio').length") == 1
    # leaving it out, or picking other speakers, takes it away
    check("S.audio.speakers='Display speakers only'")
    assert not check("signalGraph().N.spk") and not check("allItems().some(i=>i.key==='sbar')")


def test_custom_route_controls(page):
    check = page.evaluate
    check("go(7); addExtra()")
    assert check("S.extras.length===1 && S.extras[0].routes.length===0")
    check("addExtraRoute(0)")
    assert check("S.extras[0].routes.length===1 && document.querySelectorAll('.custom-route').length===1")
    check("addExtraRoute(0); addExtraRoute(0)")
    assert check("S.extras[0].routes.length===3")
    check("removeExtraRoute(0,1)")
    assert check("S.extras[0].routes.length===2 && document.querySelectorAll('.custom-route').length===2")


def test_midspan_injectors(page):
    check = page.evaluate
    check("S.infra.midspanQty=0; go(8)")
    assert check("!items().some(x=>x.key==='midspan')")
    check("S.infra.midspanQty=2; S.infra.midspanType='PoE++'; render()")
    assert check("items().some(x=>x.key==='midspan' && x.qty===2 && x.note.includes('PoE++'))")


def test_multiple_panel_locations(page):
    check = page.evaluate
    check("S.control.type='Touch panel'; S.control.panels=2; S.control.panelLocs=['Front of room','Back of room']; S.control.loc='Front of room'; diagram()")
    assert check("signalGraph().N.tp_0 && signalGraph().N.tp_1")
    assert check("signalGraph().N.tp_0.title==='Touch panel 1' && signalGraph().N.tp_1.title==='Touch panel 2'")


def test_integrated_mic_speaker_sketch(page):
    check = page.evaluate
    check("S.audio.mics=[{type:'Ceiling array',qty:1}]; S.audio._spkSet=false; S.picks.mic0='Shure MXA902'; diagram()")
    assert check("mxa902Speaker() && signalGraph().N.mic0.title.includes('mic + speaker')")
    assert check("!items().some(x=>x.key==='spk') && !items().some(x=>x.key==='amp')")
    assert check("fits(items().find(x=>x.key==='mic0'), pickOf(items().find(x=>x.key==='mic0')))===true")


def test_early_mic_model_selection(page):
    check = page.evaluate
    check("S.audio.mics=[{type:'Ceiling array',qty:1}]; go(4)")
    assert check("document.querySelector('select[onchange=\"setPick(\\'mic0\\',this.value)\"]') !== null")
    check("setPick('mic0','Shure MXA902')")
    assert check("mxa902Speaker()")


def test_sketch_zoom(page):
    check = page.evaluate
    check("go(10); setSketchZoom(2)")
    assert check("S.view.zoom===2 && document.querySelector('.diagram-zoom').style.zoom==='2'")
    check("setSketchZoom(1)")
    assert check("document.querySelector('.diagram-zoom').style.zoom==='1'")
    assert check("document.querySelector('.diagram').getAttribute('onpointerdown').includes('sketchPanStart')")
    check("openSketchViewer()")
    assert check("document.querySelector('#sketch-viewer') && document.querySelector('#sketch-viewer .sketch-viewer-bar')")
    check("closeSketchViewer()")
    assert check("!document.querySelector('#sketch-viewer')")


def test_mic_dropdown_matches_design(page):
    check = page.evaluate
    check("S.audio.mics=[{type:'Ceiling array',qty:1}]; go(4)")
    shown = "document.querySelector('select[onchange*=\"mic0\"]').value"
    assert check(shown + "===pickOf({key:'mic0',catKey:'mic_ceiling'}).slice(0,2).join(' ')")
    assert check("S.picks.mic0===undefined")
    check("setPick('mic0','Yealink CM50'); render()")
    assert check(shown + "==='Yealink CM50'")


def test_aec_warning_only_when_dsp_turned_off(page):
    check = page.evaluate
    check("S.audio.mics=[{type:'Ceiling array',qty:1}]; S.picks.mic0='Shure MXA902'; S.conf.farEnd=true")
    warned = "review().some(r=>r.text.includes('set to Not needed'))"
    assert check("S.audio.dsp==='auto' && needsDSP()===null")
    assert not check(warned)
    check("S.picks.mic0='Yealink CM50'; S.audio.dsp='Not needed'")
    assert check(warned)


def test_mxa902_usb_interface(page):
    check = page.evaluate
    check("""() => {
      S.sources=[{id:'pc',type:'Room PC',name:'Room PC',loc:'Table',conn:'HDMI'}];
      S.audio.mics=[{type:'Ceiling array',qty:1}]; S.picks.mic0='Shure MXA902'; S.conf.farEnd=true;
      window.edge=(a,b,l)=>{ return signalGraph().E.some(e=>e.a===a&&e.b===b&&e.l.includes(l)); };
      window.audioBad=()=>review().filter(r=>r.sub==='Audio'&&/no path to a mixer|No DSP USB return|Missing USB audio/.test(r.text)).length;
    }""")
    model = "(micUsbItem()?pickOf(micUsbItem())[1]:null)"
    assert check(model) == "ANIUSB-MATRIX"
    assert check("needsDSP()") is None
    assert check("edge('mic0','audusb','Dante')")
    assert check("edge('audusb','s0','USB audio')")
    assert check("edge('audusb','mic0','speaker return')")
    assert check("edge('audusb','net','Dante')")
    assert check("audioBad()") == 0
    assert "ANIUSB-MATRIX" in check("diagram()")
    check("go(STEPS.indexOf('Audio'))")
    assert page.get_by_text("USB audio interface added automatically").is_visible()
    # up to four mics share one interface; more are flagged
    check("S.audio.mics.push({type:'Ceiling array',qty:3}); S.picks.mic1='Shure MXA902'")
    assert check(model) == "ANIUSB-MATRIX" and check("audioBad()") == 0
    over = "review().some(r=>/ANIUSB-MATRIX takes 4 MXA902/.test(r.text))"
    assert not check(over)
    check("S.audio.mics[1].qty=4")
    assert check(model) == "ANIUSB-MATRIX" and check(over)
    check("S.audio.mics.pop(); delete S.picks.mic1")
    # removing it by hand brings the warning back
    check("S.picks.audusb=NONE")
    assert check(model) is None and check("audioBad()") > 0
    check("delete S.picks.audusb")
    # a laptop bridge without Dante still needs it; one with Dante does not
    check("S.sources.push({id:'lt',type:'Laptop',name:'Laptop',loc:'Table',conn:'HDMI'}); S.conf.usbBridge=true; S.picks.usb='Logitech Swytch'")
    assert check(model) == "ANIUSB-MATRIX" and check("audioBad()") == 0
    check("S.picks.usb='Shure ANIUSB-MATRIX'")
    assert check(model) is None and check("audioBad()") == 0
    check("S.conf.usbBridge=false")
    # not added where something else does the job, or there are no calls
    for change, undo in [
        ("S.picks.mic0='Shure MXA902W-S-USB'", "S.picks.mic0='Shure MXA902'"),
        ("S.picks.mic0='Shure MXA920'", "S.picks.mic0='Shure MXA902'"),
        ("S.audio.dsp='Open-architecture DSP'", "S.audio.dsp='auto'"),
        ("S.conf.farEnd=false", "S.conf.farEnd=true"),
    ]:
        check(change)
        assert check(model) is None, change
        check(undo)
        assert check(model) == "ANIUSB-MATRIX", undo


def test_sketch_lines_are_clean(page):
    """Lines keep their own lanes, don't step for no reason, stay out of other boxes, and labels stay off lines."""
    r = page.evaluate("""() => {
      Object.assign(S.project,{length:32,width:20,seats:14});
      ['Room PC','Media player','Document camera'].forEach(t=>addSource(t)); addSource(); addDisplay(4);
      S.displays.forEach(d=>d.dist=80); addCamera(); addCamera(); S.cameras.forEach(c=>c.conn='HDBaseT');
      S.audio.mics=[{type:'Ceiling array',qty:2},{type:'Gooseneck',qty:2},{type:'Wireless lav',qty:2}];
      S.conf.farEnd=true; S.conf.avBridge=true; S.audio.program=true; S.audio.assist=true;
      S.control.type='Touch panel'; S.control.panels=2; routeAll(true); diagram();
      const L=LAST_LAYOUT, segs=[], bad=[];
      L.routes.forEach((r,i)=>r.pts.slice(1).forEach((q,j)=>{ const p=r.pts[j], h=Math.abs(p[1]-q[1])<1;
        segs.push({i,r,h,k:h?p[1]:p[0],a:Math.min(p[h?0:1],q[h?0:1]),b:Math.max(p[h?0:1],q[h?0:1])}); }));
      const name=s=>s.r.a+'>'+s.r.b, over=(a,b,c,d)=>Math.min(b,d)-Math.max(a,c);
      segs.forEach(s=>{
        segs.forEach(t=>{ if(t.i>s.i && t.h===s.h && Math.abs(t.k-s.k)<=1.5 && over(s.a,s.b,t.a,t.b)>3) bad.push('shared lane '+name(s)+' '+name(t)); });
        Object.values(L.N).forEach(n=>{ if(n.kind==='spk'||n.id===s.r.a||n.id===s.r.b) return;
          const [k0,k1,a0,a1]=s.h?[n.y,n.y+n.h,n.x,n.x+n.w]:[n.x,n.x+n.w,n.y,n.y+n.h];
          if(s.k>k0+2 && s.k<k1-2 && over(s.a,s.b,a0,a1)>4) bad.push(name(s)+' through '+n.id); });
        L.labels.forEach(l=>{ if(l.on) return; const [k0,k1,a0,a1]=s.h?[l.ry+2,l.ry+9,l.rx+3,l.rx+l.w-3]:[l.rx+3,l.rx+l.w-3,l.ry+1,l.ry+10];
          if(s.k>k0 && s.k<k1 && over(s.a,s.b,a0,a1)>0) bad.push('label '+l.t+' on '+name(s)); }); });
      const rows=S.displays.map((d,i)=>L.N['rx'+i]&&L.N['rx'+i].y===L.N['d'+i].y);
      const cam=L.routes.find(r=>r.a==='cam0'&&r.b==='ctx0');
      return {bad,rows,camStraight:cam.pts.length===2,routes:L.routes.length};
    }""")
    assert r["routes"] > 30 and r["bad"] == [], r
    assert r["rows"] == [True] * 4 and r["camStraight"], r


def test_sketch_core_wiring_is_clear(page):
    """Lines beside the core stay inside the rack, off its border and off the boxes, and a label may only sit on its own line."""
    for net_lines in ("true", "false"):
        for refs in ("Matching references", "Lines"):
            r = page.evaluate("""([net,refs]) => {
              S=blank(); addSource('Room PC'); addSource(); addDisplay(1); addDisplay(1); S.displays[1].dist=80;
              S.sources.forEach(x=>x.dist=10); addCamera(); addCamera(); S.cameras.forEach(c=>c.conn='IP / NDI');
              S.audio.mics=[{type:'Ceiling array',qty:1},{type:'Gooseneck',qty:2}]; S.conf.farEnd=true; S.audio.program=true;
              S.routing.mode='AV bridge'; S.routing.da='on'; S.control.type='Touch panel'; S.control.scheduler=true;
              S.infra.rackLoc='Closet / IDF'; S.view.netLines=net==='true'; S.view.paths=refs; routeAll(true); diagram();
              const L=LAST_LAYOUT, bad=[], rack=L.zones.find(z=>z.rack), over=(a,b,c,d)=>Math.min(b,d)-Math.max(a,c); let beside=0;
              L.routes.forEach(r=>r.pts.slice(1).forEach((q,j)=>{ const p=r.pts[j], name=r.a+'>'+r.b; if(Math.abs(p[0]-q[0])>.5) return;
                const x=p[0], y0=Math.min(p[1],q[1]), y1=Math.max(p[1],q[1]);
                L.zones.forEach(z=>{ if([z.x,z.x+z.w].some(b=>Math.abs(b-x)<7) && over(y0,y1,z.y,z.y+z.h)>4) bad.push(name+' on border of '+z.label); });
                Object.values(L.N).forEach(n=>{ if([n.x,n.x+n.w].some(b=>Math.abs(b-x)<10) && over(y0,y1,n.y,n.y+n.h)>4) bad.push(name+' hugs '+n.id); });
                if(L.N[r.a].col===3 && L.N[r.b].col===3 && r.pts.length>2){ beside++; if(x<rack.x||x>rack.x+rack.w) bad.push(name+' leaves the rack'); } }));
              L.labels.filter(l=>l.on).forEach(l=>{ const h=l.h, on=L.routes.filter(r=>r.pts.slice(1).some((q,j)=>{ const p=r.pts[j];
                  return over(Math.min(p[0],q[0])-.5,Math.max(p[0],q[0])+.5,l.rx,l.rx+l.w)>0 && over(Math.min(p[1],q[1])-.5,Math.max(p[1],q[1])+.5,l.ry,l.ry+h)>0; }));
                if(on.length!==1) bad.push('label '+l.t+' covers '+on.length+' lines'); });
              return {bad,beside,da:!!L.N.da};
            }""", [net_lines, refs])
            assert r["bad"] == [] and r["beside"] > 0 and r["da"], (net_lines, refs, r)


def test_sketch_network_audio_is_marked(page):
    """Audio over the network must not look like an audio cable, and its label says what it carries."""
    room = """dsp => { S=blank(); addSource('Room PC'); addDisplay(1); S.conf.farEnd=true; S.audio.program=true; S.routing.mode='AV bridge';
      S.audio.mics=[{type:'Ceiling array',qty:1},{type:'Gooseneck',qty:2}]; S.picks.mic0='Shure MXA902'; S.audio.dsp=dsp; S.view.netLines=true; routeAll(true);
      const svg=diagram(), L=LAST_LAYOUT, dash=(a,b)=>(svg.match(new RegExp('data-e="'+a+'>'+b+':[^>]*?stroke-dasharray="([^"]*)"'))||[])[1]||'';
      const out=L.routes.filter(r=>r.k==='audio').map(r=>({l:L.E.find(e=>e.a===r.a&&e.b===r.b&&e.k==='audio').l,style:r.style,dash:dash(r.a,r.b)}));
      return {out,labels:L.labels.map(l=>l.t),legend:svg.includes('Audio over network (no separate cable)')}; }"""
    r = page.evaluate(room, "Open-architecture DSP")
    by = {o["l"]: o for o in r["out"]}
    for label in ("Dante mic", "Dante speaker return"):
        assert by[label]["style"] == "netaudio" and by[label]["dash"] and label in r["labels"], (label, r)
    for label in ("analog mic", "analog program audio · Room PC 1"):
        assert by[label]["style"] == "audio" and not by[label]["dash"] and label in r["labels"], (label, r)
    assert r["legend"]
    # draw.io gets the same dash and legend entry
    xml = page.evaluate("""async () => { let b; const keep=shareOrDownload; shareOrDownload=x=>{b=x}; try{ exportDrawio(); } finally { shareOrDownload=keep; } return b.text(); }""")
    assert xml.count("dashPattern=10 3 2 3") == 3 and "Audio over network (no separate cable)" in xml
    # no network audio in the room: no legend entry for it
    page.evaluate("S.audio.mics=[{type:'Gooseneck',qty:2}]")
    assert "Audio over network" not in page.evaluate("diagram()")


def test_sketch_extenders_do_not_stack(page):
    """With no switcher, each source-to-display run has its own Tx/Rx pair; every box must be visible."""
    r = page.evaluate("""() => {
      addSource('Room PC'); addSource(); addDisplay(1); addDisplay(1); S.displays.forEach(d=>d.dist=90);
      S.routing.mode='Direct connection'; routeAll(true); diagram();
      const ns=Object.values(LAST_LAYOUT.N).filter(n=>n.kind!=='spk'), hits=[];
      ns.forEach((a,i)=>ns.slice(i+1).forEach(b=>{ if(a.x<b.x+b.w&&b.x<a.x+a.w&&a.y<b.y+b.h&&b.y<a.y+a.h) hits.push(a.id+'/'+b.id); }));
      return {hits,rx:ns.filter(n=>/^drx/.test(n.id)).length};
    }""")
    assert r == {"hits": [], "rx": 4}, r


def test_review_items_link_to_fields(page):
    room(page)
    check = page.evaluate
    # every review item must point at a real step, and any named field must exist there
    bad = check("""() => review().map(r=>({t:r.text,...reviewTarget(r)})).filter(g=>{
      if(!STEPS[g.step]) return true; go(g.step);
      return g.k && !document.querySelector('#view [data-k="'+CSS.escape(g.k)+'"]'); })""")
    assert not bad, bad
    check("go(9)")
    page.locator(".rvitem", has_text="Room length/width unknown").locator(".rvgo").click()
    assert check("STEPS[step]==='Project' && document.activeElement.dataset.k==='project.length'")
    check("go(8)")
    assert check("document.querySelectorAll('.rvitem').length===0")
    page.locator(".rvsum button").click()
    assert check("STEPS[step]==='Review' && document.querySelectorAll('.rvitem').length===review().length")


def test_step_checkmarks(page):
    check = page.evaluate
    check("for(let i=0;i<11;i++) go(i)")
    assert check("document.querySelectorAll('#steps .done').length===0")
    check("addCamera()")
    assert check("document.querySelector('#steps .done').textContent.includes('Cameras')")


def test_phone_layout(page):
    page.set_viewport_size({"width": 390, "height": 844})
    room(page)
    check = page.evaluate
    for i in range(11):
        check(f"go({i})")
        assert check("document.documentElement.scrollWidth<=innerWidth"), i
    page.locator(".menubtn").click()
    assert page.get_by_role("button", name="Export").is_visible()
    page.locator("h2").first.click()
    assert not page.get_by_role("button", name="Export").is_visible()
    scope = page.locator('[data-k="scope.src_pc"]')
    assert not scope.is_visible()
    page.locator("tr.brow", has=scope).locator(".rowtog").click()
    select(page, "scope.src_pc", "OFE")
    assert scope.is_visible()  # stays open after the page redraws


def test_cable_inventory(page):
    check = page.evaluate
    room(page)
    rows = lambda: check("cableList()")
    find = lambda text, a="", b="": [r for r in rows() if text in r["type"] and a in r["from"] and b in r["to"]]
    # one CAT cable carries HDBaseT and RS-232, and optional displays are marked
    hdbt = find("HDBaseT")
    assert [r["qty"] for r in hdbt] == [1, 1], rows()
    assert all(r["patch"] for r in find("RS-232")) and "RS-232" in hdbt[0]["note"]
    assert [r["opt"] for r in hdbt] == [False, True]
    assert find("SDI", "Camera 1")
    # Dante is on the network cable, never a cable of its own; the analog feed is
    assert not any("Dante" in r["type"] for r in rows())
    check("()=>{ S.audio.mics.push({type:'Custom audio device',name:'Wall box',conn:'Dante',qty:2}); render(); }")
    assert [(r["type"], r["qty"]) for r in find("", "Wall box")] == [("CAT6 (network)", 2)], rows()
    # a known distance goes on the long leg only
    check("()=>{ S.displays[0].dist='80'; render(); }")
    assert find("HDBaseT", "Display 1")[0]["len"] == 80 and find("HDMI", "", "Display 1")[0]["patch"]
    # every unit is counted, each panel has a port
    check("()=>{ S.audio.mics[0].qty=3; S.audio.mics.push({type:'Gooseneck',qty:2}); S.control.type='Touch panel'; S.control.panels=3; render(); }")
    assert find("Shielded audio", "Ceiling array")[0]["qty"] == 3 and find("Shielded audio", "Gooseneck")[0]["qty"] == 2
    assert len(find("network", "Touch panel")) == 3
    # drawing choices do not change the list
    base = rows()
    for mode in ("Conceptual", "Detailed"):
        for paths in ("Matching references", "Draw every path"):
            check("([m,p])=>{ S.view.mode=m; S.view.paths=p; render(); }", [mode, paths])
            assert rows() == base, (mode, paths)
    # last section of the sketch step, and in the PDF and CSV
    assert check("()=>{ const c=document.querySelector('#cables'), b=[...document.querySelectorAll('#view table.bom')][0]; return !!(b.compareDocumentPosition(c)&4) && c.textContent.includes('Every cable run'); }")
    assert check("""async()=>{ const seen=[], f=CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText=function(t,...a){ seen.push(t); return f.call(this,t,...a); };
      try{ await buildPDFBlob(); } finally { CanvasRenderingContext2D.prototype.fillText=f; }
      const at=l=>seen.findIndex(t=>t.startsWith(l)); return at("CABLE INVENTORY")>at("EQUIPMENT LIST") && at("EQUIPMENT LIST")>=0; }""")
    csv = check("""async()=>{ let b; const k=dl; dl=(x)=>b=x; try{ exportCables(); } finally { dl=k; } return b.text(); }""")
    assert len(csv.splitlines()) == len(base) + 1 and '"80"' in csv


def test_cables_between_rooms(page):
    check = page.evaluate
    check("""()=>{ addSource("Room PC"); addDisplay(1); routeAll(true); window.prompt=()=>"Overflow"; addRoom(); addSource("Room PC"); addDisplay(1); routeAll(true);
      const [f,t]=P.rooms.map(r=>r.id), L=(what,via,src,dst)=>addLink({from:f,to:t,what,via,src,dst,note:""});
      L("Video + audio","HDBaseT","all","all"); L("Audio","Dante / network audio","program","speakers"); L("Audio","Analog audio","program","speakers"); L("Network (switch uplink)","Fiber (SFP)","",""); }""")
    per = check("P.rooms.map((r,i)=>{ S=r.state; P.cur=i; diagram(); return cableList().filter(c=>/room/.test(c.note)); })")
    kinds = [[(r["type"].split(" ")[0], r["qty"]) for r in rows] for rows in per]
    # each shared cable is bought once, and Dante adds none
    assert sorted(kinds[0]) == [("CAT6A", 1), ("Fiber", 1), ("Shielded", 1)], per
    assert sorted(kinds[1]) == [("CAT6A", 0), ("Fiber", 0), ("Shielded", 0)], per


def test_equipment_matches_the_room(page):
    """A closet rack, USB cameras and one projector: lines, power and warnings have to agree with each other."""
    check = page.evaluate
    check("""() => {
      addSource(); addSource("Wireless presentation"); addDisplay(1); addCamera(); addCamera();
      S.sources[0].name="Laptop at table"; S.sources.forEach(s=>{ s.loc="Table"; s.dist=3; });
      Object.assign(S.displays[0],{type:"Projector + screen",size:102,dist:30,tx:"HDBaseT"});
      S.cameras.forEach(c=>Object.assign(c,{name:"PTZ",type:"PTZ",conn:"USB",mount:"Ceiling"}));
      S.picks.cam_cam_ptz="Crestron 1 Beyond i20"; S.picks.src_wireless="Crestron AirMedia AM-3200";
      Object.assign(S.control,{type:"Touch panel",panels:2,screen:true});
      S.conf.avBridge=true; S.routing.da="on"; S.infra.rackLoc="Closet / IDF"; routeAll(true); go(10); }""")
    line = lambda key: check("k=>{ const i=items().find(x=>x.key===k); return i&&[i.role,...pickOf(i).slice(0,2),i.note].join(' | '); }", key)
    warned = lambda text: check("t=>review().filter(r=>r.text.includes(t)).length", text)
    disp = check("S.displays[0].id")
    # power: both cameras and the AirMedia take PoE switch ports; the AV bridge has its own injector
    types = check("Object.fromEntries(LAST_PORTS.map(p=>[p.name,p.type]))")
    assert types["PTZ 1"] == types["PTZ 2"] == "PoE · IP control", types
    assert sum(t.startswith("PoE+") for t in types.values()) == 1, types
    assert sum("PoE" in t for t in types.values()) == 6, types  # + DSP and two panels
    # equipment lines
    assert "Projection screen" in line("scr_" + disp) and "motorized" in line("scr_" + disp) and '102"' in line("scr_" + disp)
    assert "screen" not in line("disp_" + disp).lower()
    assert "BGR floor rack" in line("rack"), line("rack")
    assert "2 in (sources)" in line("core"), line("core")
    assert line("da").endswith("switcher out → 1 display") and "2 relays" in line("proc")
    assert "PTZ 1: Ceiling, USB → Laptop at table; PTZ 2" in line("cam_cam_ptz")
    assert "Custom Custom" not in check("document.querySelector('#view').textContent")
    # warnings, each with somewhere to fix it
    assert warned("looks too short") == 2 and warned("AV bridge has no camera") == 1 and warned("only one display to feed") == 1
    assert check("review().filter(r=>/^PTZ 2: USB/.test(r.text)).map(r=>reviewTarget(r).k)") == ["cameras.1.conn"]
    # an optional display takes its screen with it
    assert check("S.displays[0].scope='Optional', scopeOf(items().find(i=>i.key.startsWith('scr_')))") == "Optional"
    # fixing the room clears the warnings
    check("""() => { S.sources.forEach(s=>s.dist=40); S.routing.da="auto"; S.cameras[0].conn="HDBaseT"; S.infra.rackLoc="Credenza"; S.control.screen=false; go(10); }""")
    assert "(sources + cameras)" in line("core") and "credenza" in line("rack") and "Fixed-frame" in line("scr_" + disp)
    assert not (warned("looks too short") or warned("AV bridge has no camera") or warned("only one display to feed"))
    # network cameras are labelled with the power the picked model needs
    check("S.cameras[0].conn='IP / NDI', S.picks.cam_cam_ptz='Panasonic AW-UE80', go(10)")
    assert check("LAST_PORTS.find(p=>p.dev==='cam0').type") == "PoE++ · IP/NDI"
    check("S.picks.cam_cam_ptz='Vaddio PrimeSHOT 20 HDMI', go(10)")
    assert check("LAST_PORTS.find(p=>p.dev==='cam0').type") == "LAN · IP/NDI"


def test_carries_audio(page):
    """"Carries audio" on a source shows on its cable and on the feed to the DSP, and is checked against the speakers."""
    check = page.evaluate
    check("""() => {
      addSource(); addSource("Wireless presentation"); addDisplay(1); S.sources[0].name="Laptop"; S.sources[1].name="Wireless";
      S.sources.forEach(s=>s.dist=20); Object.assign(S.displays[0],{type:"Projector + screen",size:102,dist:60});
      S.audio.mics=[{type:"Ceiling array",qty:2}]; S.picks.mic0="Shure MXA925"; S.picks.dsp="Shure P300-IMX"; S.picks.core="Crestron HD-PS401";
      S.conf.farEnd=true; S.control.type="Touch panel"; S.infra.rackLoc="Credenza"; routeAll(true); go(10); }""")
    label = lambda a, b: check("([a,b])=>LAST_LAYOUT.E.filter(e=>e.a===a&&e.b===b&&e.k!=='net').map(e=>e.l).join()", [a, b])
    shown = lambda: check("LAST_LAYOUT.labels.map(l=>l.t)")
    warned = lambda t: check("t=>review().filter(r=>r.text.startsWith(t)).map(r=>{ const g=reviewTarget(r); return [STEPS[g.step],g.k,r.text]; })", t)
    cables = lambda: check("cableTotals(cableList()).map(t=>[t.type,t.qty])")
    assert label("s0", "core") == label("s1", "core") == "HDMI + audio"
    assert label("core", "dspx") == "analog program audio · Laptop, Wireless"
    assert "analog program audio · Laptop, Wireless" in shown() and shown().count("HDMI + audio") == 2, shown()
    assert sum(r == "carries audio too" for r in check("cableList().filter(r=>r.type==='HDMI').map(r=>r.note)")) == 2
    xml = check("""async () => { let b; const keep=shareOrDownload; shareOrDownload=x=>{b=x}; try{ exportDrawio(); } finally { shareOrDownload=keep; } return b.text(); }""")
    assert "analog program audio&lt;br&gt;Laptop, Wireless" in xml
    before = cables()
    assert not warned("Source audio") and not warned("Program audio")
    # untick one source, then both: only the labels and the warning change, never the cable count
    check("S.sources[1].audio=false, go(10)")
    assert label("s1", "core") == "HDMI" and label("core", "dspx") == "analog program audio · Laptop" and cables() == before
    check("S.sources[0].audio=false, go(10)")
    assert label("core", "dspx") == "analog program audio" and cables() == before
    assert warned("Program audio is on")[0][:2] == ["Sources", "sources.0.audio"]
    check("S.audio.program=false, go(10)")
    assert not warned("Program audio is on")
    # sound with nowhere to play
    check("S.audio.program=true, S.sources.forEach(s=>s.audio=true), S.audio.speakers='None', go(10)")
    w = warned("Source audio has no path")
    assert len(w) == 1 and w[0][:2] == ["Audio", "audio.speakers"] and "Laptop, Wireless" in w[0][2], w


def test_open_items_offer_gear(page):
    room(page)
    page.evaluate("""() => {
      Object.assign(S.project, {seats: '60', ceiling: 'Open / exposed'});
      S.audio.assist = true;
      S.audio.mics = [{type: 'Ceiling array', qty: 1}];
      S.sources = []; S.routes = {};
      S.cameras = [{id: 'rear', name: 'Rear', type: 'PTZ', mount: 'Rear wall', purpose: 'Whole room', conn: 'USB', target: 'Auto'}];
      S.conf.farEnd = true; S.audio.dsp = 'Not needed';
      save(); go(STEPS.indexOf('Review'));
    }""")
    # every offered fix must clear its own item, and Undo must put the room back
    tried = page.evaluate("""() => {
      const bad = [], sort = x => Array.isArray(x) ? x.map(sort) : x && typeof x === 'object' ? Object.fromEntries(Object.keys(x).sort().map(k => [k, sort(x[k])])) : x;
      const snap = () => { const c = JSON.parse(JSON.stringify(S)); delete c.visited; return JSON.stringify(sort(c)); };
      review(); const R = review(), before = snap(); let n = 0;
      R.forEach(r => gearFixes(r, R).forEach(f => {
        n++; f.cam ? applyCamFix(S.cameras[0].id, f.cam) : applyGearFix(r.id, f.id);
        if (review().some(x => x.text === r.text)) bad.push('stays: ' + f.label);
        undoFix(); review();
        if (snap() !== before) bad.push('undo: ' + f.label);
      }));
      const labels = R.flatMap(r => gearFixes(r, R).map(f => f.label));
      return {n, bad, labels};
    }""")
    assert tried["n"] >= 6 and not tried["bad"], tried
    for want in ("laptop", "USB", "receivers", "mounting kit"):
        assert any(want in x for x in tried["labels"]), (want, tried["labels"])
    # the extender is drawn between the camera and the computer, and leaves with the camera
    page.evaluate("""() => { addSource('Room PC'); const r = review().find(x => /USB camera on the/.test(x.text));
      applyGearFix(r.id, gearFixes(r, review())[0].id); }""")
    assert page.evaluate("S.extras.filter(x => x.fix === 'usbext:rear').length") == 1
    pairs = page.evaluate("signalGraph().E.filter(e => e.k === 'usb').map(e => [e.a, e.b])")
    ext = "x_" + page.evaluate("S.extras.find(x => x.fix === 'usbext:rear').id")
    pc = "s" + str(page.evaluate("S.sources.findIndex(x => x.type === 'Room PC')"))
    assert ["cam0", ext] in pairs and [ext, pc] in pairs and ["cam0", pc] not in pairs, pairs
    page.evaluate("del('cameras', 0)")
    assert page.evaluate("S.extras.length") == 0


def test_easyip_cameras_on_hdmi_offer_the_mixer(page):
    room(page)
    page.evaluate("""() => {
      Object.assign(S.sources[0], {type: 'Laptop (HDMI/USB-C)', name: 'Laptop'}); S.sources.length = 1;
      S.cameras = ['Presenter', 'Audience'].map((name, i) => ({id: 'c' + i, name, type: 'PTZ', mount: 'Ceiling', purpose: 'Whole room', conn: 'HDMI', target: 'Auto'}));
      S.picks.cam_cam_ptz = 'Vaddio EasyIP 20'; S.conf.farEnd = true; S.conf.usbBridge = S.conf.avBridge = false;
      save(); render(); review();
    }""")
    check = page.evaluate
    offers = "review().filter(r=>/camera-to-USB converter/.test(r.text)).map(r=>gearFixes(r,review()).map(f=>f.label))"
    caps = "signalGraph().N.filter ? signalGraph().N.filter(n=>/^cap/.test(n.id)) : Object.values(signalGraph().N).filter(n=>/^cap/.test(n.id))"
    assert check(offers) == [["Use an EasyIP Mixer instead", "Add an INOGENI 4K2USB3"]] * 2, check(offers)
    assert [(n["title"], n["sub"]) for n in check(caps)] == [("Camera-to-USB converter", "Model not chosen")] * 2
    fix = """i => { const R = review(), r = R.find(r => /camera-to-USB converter/.test(r.text)); applyGearFix(r.id, gearFixes(r, R)[i].id); }"""
    # choosing a converter names it on the sketch
    check(fix, 1)
    assert "INOGENI 4K2USB3" in [n["sub"] for n in check(caps)]
    check("undoFix()")
    # the mixer replaces both converters and feeds the laptop
    check(fix, 0)
    assert check(caps) == [] and check(offers) == []
    assert check("pickOf(items().find(i=>i.key==='avb'))[1]") == "EasyIP Mixer"
    assert check("signalGraph().E.some(e=>e.a==='avb' && e.b==='s0' && e.k==='usb')")
    assert not check("pathChecks().some(x=>x.startsWith('[C|Cameras'))"), check("pathChecks()")
    check("undoFix()")
    assert len(check(caps)) == 2 and check("S.cameras.every(c=>c.conn==='HDMI') && !S.conf.avBridge")
    # other cameras can't feed the mixer
    check("S.picks.cam_cam_ptz = 'Vaddio PrimeSHOT 20 HDMI'; save(); render()")
    assert all("Mixer" not in x for o in check(offers) for x in o)


def test_network_cameras_reach_a_computer(page):
    room(page)
    check = page.evaluate
    # A laptop room with two EasyIP cameras, a USB bridge and a plain switcher
    check("""() => {
      Object.assign(S.sources[0],{type:'Laptop (HDMI/USB-C)',name:'Laptop'}); S.sources.length=1;
      addSource('Wireless presentation'); S.displays.length=1; S.displays[0].role='Main presentation'; S.cameras=[]; addCamera(); addCamera();
      S.cameras.forEach((c,i)=>Object.assign(c,{name:['Presenter','Audience'][i],target:'Guest laptop'}));
      S.picks={cam_cam_ptz:'Vaddio EasyIP 20',core:'Crestron HD-PS401'}; S.routing.mode='auto'; S.routes={};
      Object.assign(S.conf,{farEnd:true,usbBridge:true,avBridge:false,audioHost:'Auto'}); routeAll(true); go(9); }""")
    cam = lambda: check("review().filter(r=>/^(Presenter|Audience) /.test(r.text)&&r.sub==='Cameras'&&/can.t reach|has no complete|network only/.test(r.text)).map(r=>[r.sev,r.text])")
    edges = lambda: check("LAST_LAYOUT.E.map(e=>[e.a,e.b,e.l])")
    before = check("JSON.stringify([S.conf,S.picks,S.cameras,S.routing])")
    w = cam()
    assert len(w) == 2 and all(x[0] == "CRITICAL" for x in w), w
    assert "can't reach Laptop: the USB bridge can't take network video" in w[0][1] and "add an EasyIP Mixer, or switch the cameras to HDMI" in w[0][1], w
    core = check("pickOf(items().find(i=>i.key==='core'))[1]")
    # one tap: the mixer goes in, both cameras clear, and the switcher stays
    page.locator(".rvitem", has_text="Presenter can't reach").get_by_role("button", name="Add an EasyIP Mixer").click()
    assert not cam(), cam()
    assert check("pickOf(items().find(i=>i.key==='avb'))[1]") == "EasyIP Mixer"
    assert core == "HD-PS401" and check("pickOf(items().find(i=>i.key==='core'))[1]") == core
    assert not check("review().filter(r=>/AV bridge has no camera|undersized|spare IP/.test(r.text)).map(r=>r.text)")
    check("go(10)")
    e = edges()
    for want in (["cam0", "net", None], ["avb", "net", "IP camera video"], ["avb", "usb", "USB camera"], ["s0", "usb", "USB"]):
        assert any(x[0] == want[0] and x[1] == want[1] and want[2] in (None, x[2]) for x in e), (want, e)
    assert not any(x[0] == "avb" and x[1] == "core" for x in e)
    # undo restores exactly what was there, and keeps edits made since
    check("S.project.name='Kept'")
    page.locator("#fixtoast button").click()
    assert check("JSON.stringify([S.conf,S.picks,S.cameras,S.routing])") == before and check("S.project.name") == "Kept"
    assert len(cam()) == 2
    # the other button
    check("go(9)")
    page.locator(".rvitem", has_text="Audience can't reach").get_by_role("button", name="Switch cameras to HDMI").click()
    assert not cam() and check("S.cameras.every(c=>c.conn==='HDMI')")
    page.locator("#fixtoast button").click()
    # cameras without HDMI are never told to use it; Q-SYS cameras get the Q-SYS bridge
    fixes = lambda: check("camFixes(0).map(f=>f.id)")
    check("S.picks.cam_cam_ptz='Vaddio EasyIP 10',render()"); assert fixes() == ["mixer"]
    check("S.picks.cam_cam_ptz='Q-SYS NC-12x80',render()"); assert fixes() == ["qsys", "hdmi"]
    check("applyCamFix(S.cameras[0].id,'qsys')"); assert not cam() and check("!S.conf.avBridge")
    check("undoFix(),S.picks.cam_cam_ptz='Panasonic AW-UE80',render()")
    assert check("camFixes(0)[0].label") == "Change to EasyIP cameras + EasyIP Mixer"
    check("applyCamFix(S.cameras[0].id,'mixer')"); assert not cam()
    # a bridge that takes only HDMI is still flagged
    check("undoFix(),S.picks.cam_cam_ptz='Vaddio EasyIP 20',S.conf.avBridge=true,S.picks.avb='Vaddio AV Bridge 2x1',render()")
    assert len(cam()) == 2 and "AV Bridge 2x1 can't take network video" in cam()[0][1], cam()
    # HDMI cameras into an AV bridge reach a laptop as well as a room PC
    check("delete S.picks.avb,S.cameras.forEach(c=>{c.conn='HDMI';c.target='AV bridge'}),S.conf.usbBridge=false,render()")
    assert not cam(), cam()
    # with no laptop, the bridge feeds the room PC even if the USB bridge is on
    check("S.sources[0].type='Room PC',S.conf.usbBridge=true,render()")
    assert not cam(), cam()


def test_sketch_lines_keep_clear_of_boxes(page):
    # laptop far from the rack, ceiling cameras and wireless mics: USB lines used to skim the HDBaseT and receiver boxes
    near = page.evaluate("""() => {
      Object.assign(S.project,{name:'Test',roomType:'Boardroom',length:40,width:30,seats:14});
      addSource();S.sources[0].name='Laptop';S.sources[0].dist=40;addSource('Wireless presentation');Object.assign(S.sources[1],{name:'Wireless',loc:'Ceiling',dist:40});addDisplay(1);Object.assign(S.displays[0],{type:'Projector',dist:60});addCamera();addCamera();S.cameras.forEach((c,i)=>{c.conn='HDBaseT';c.mount='Ceiling';c.dist=40;c.name=i?'Audience Camera':'Presenter Camera';c.loc='Ceiling'});
      S.audio.mics.push({type:'Gooseneck',qty:1},{type:'Wireless lav',qty:1},{type:'Wireless handheld',qty:2});S.audio.program=true;S.audio.dsp='Open-architecture DSP';S.picks.dsp='Biamp TesiraFORTÉ X 800';S.picks.avbridge='Vaddio AV Bridge MatrixMIX';S.audio.speakers='Ceiling';S.audio._spkSet=true;S.conf.farEnd=true;S.conf.avBridge=true;S.routing.mode='AV bridge';S.control.type='Touch panel';S.control.panels=2;S.control.screen=true;S.infra.rackLoc='Credenza';routeAll(true);
      diagram(); const L = LAST_LAYOUT, out = [];
      L.routes.forEach(r => { for (let j = 1; j < r.pts.length; j++) {
        const [a, b] = r.pts[j-1], [c, d] = r.pts[j];
        Object.values(L.N).forEach(n => { if (n.kind === "spk" || n.id === r.a || n.id === r.b) return;
          if (Math.max(a, c) > n.x - 6 && Math.min(a, c) < n.x + n.w + 6 && Math.max(b, d) > n.y - 6 && Math.min(b, d) < n.y + n.h + 6) out.push(`${r.a}>${r.b} at ${n.id}`); });
      } });
      return {out, usb: L.routes.filter(r => /^(core|dspx)$/.test(r.a) && r.b === "s0").length};
    }""")
    assert near["usb"] == 2 and not near["out"], near


def test_analog_sources_are_wired(page):
    check = page.evaluate("""() => {
      const src=(name,type,o={})=>S.sources.push({id:uid(),name,type,loc:"Equipment rack",audio:true,...o});
      addDisplay(1); addSource("Room PC");
      src("Deck","VHS / VCR"); src("Panel","Custom…",{custom:"Aux panel",conn:"Composite",loc:"Lectern",dist:60}); src("Records","Turntable / record player");
      S.audio.program=true; S.audio.speakers="Ceiling"; S.audio._spkSet=true; S.audio.speakerCount=4; routeAll(true);
      const edges=()=>signalGraph().E.map(e=>[e.a,e.b,e.l].join("|")), qty=k=>(items().find(i=>i.key===k)||{}).qty||0, text=()=>review().map(r=>r.text);
      const out={edges:edges(), qty:[qty("phono"),qty("media_scaler")], cables:cableList().map(c=>[c.type,c.from,c.to].join("|")), text:text(), inputs:videoInputs()};
      go(STEPS.indexOf("Sources")); out.menu=[...document.querySelectorAll('[data-k$=".mediaPath"]')].map(e=>e.value); out.transport=!!document.querySelector('[data-k="sources.3.tx"]');
      S.picks.media_scaler=NONE; S.picks.phono=NONE; out.off=text().filter(t=>/is set to None/.test(t)); out.offEdges=edges();
      out.labels=[/^Scaler is set/,/^Phono preamp is set/].map(re=>{ const R=review(), r=R.find(x=>re.test(x.text)), f=gearFixes(r,R)[0]; if(f) applyGearFix(r.id,f.id); return f&&f.label; });
      out.back=[qty("phono"),qty("media_scaler")];
      S.picks={}; S.sources[3].mediaPath="Built-in line output"; out.line=edges(); out.linePhono=qty("phono");
      S.audio.speakers="None"; S.audio.speakerCount=""; out.lost=text().filter(t=>/^Record player/.test(t));
      return out; }""")
    e = check["edges"]
    assert "s1|sc1|Composite + audio" in e and "sc1|core|HDMI + audio" in e, e
    assert "s2|sc2|Composite + audio" in e and "sc2|tx2|HDMI + audio" in e, e
    assert "s3|ph3|phono" in e and "ph3|dspx|analog audio" in e, e
    assert not any(x.startswith("s3|core") for x in e), e
    assert check["qty"] == [1, 2] and check["inputs"] == 3, check
    assert "Composite video cable|Deck|Scaler (Deck)" in check["cables"], check["cables"]
    assert not any("Records isn't routed" in t or t.startswith("Record player") for t in check["text"]), check["text"]
    assert check["menu"] == ["Composite → HDMI scaler", "Phono → preamp → line audio"] and not check["transport"], check
    assert len(check["off"]) == 2 and "s1|core|Composite + audio" in check["offEdges"], check
    assert check["back"] == [1, 2], (check["back"], check["labels"])
    assert "s3|dspx|analog audio" in check["line"] and check["linePhono"] == 0, check
    assert check["lost"], check


def test_av_over_ip_everything_on_the_switch_is_encoded_or_decoded(page):
    """HDMI, SDI and analog audio never plug straight into the AV network switch, and the list counts every box drawn."""
    result = page.evaluate("""() => {
      const s=blank();P.rooms[P.cur].state=s;S=s;
      addSource("Laptop (HDMI/USB-C)");addSource("Room PC");addDisplay(1);
      addCamera();Object.assign(S.cameras.at(-1),{conn:"HDMI",target:"Room video"});
      S.extras.push({id:"p1",role:"Media player",cat:"Video",make:"",model:"",qty:1,fn:{vsrc:true},routes:[]});
      S.extras.push({id:"r1",role:"Recorder",cat:"Video",make:"",model:"",qty:1,fn:{vdst:true},routes:[]});
      S.audio.program=true;S.audio.speakers="Ceiling";S.audio._spkSet=true;S.conf.farEnd=true;S.conf.avBridge=true;S.conf.usbBridge=true;
      S.routing.mode="AV over IP";routeAll(true);diagram();
      const {N,E}=signalGraph(),L=items(),qty=k=>(L.find(i=>i.key===k)||{}).qty||0,count=re=>Object.keys(N).filter(k=>re.test(k)).length;
      return {direct:E.filter(e=>(e.a==="core"||e.b==="core")&&/video|audio/.test(e.k)&&!/^1 GbE/.test(e.l)).map(e=>[e.a,e.b,e.l]),
        enc:[qty("enc"),count(/^(enc\\d|xe_)/)],dec:[qty("dec"),count(/^(dec\\d|xd_)/)],
        cam:!!N.xe_cam0,feed:E.some(e=>e.a==="xd_pgm"&&e.b==="dspx"&&e.k==="audio"),
        open:review().filter(r=>/camera encoder|encoder or decoder is missing/.test(r.text)).length};
    }""")
    assert result["direct"] == [], result
    assert result["enc"][0] == result["enc"][1] > 2 and result["dec"][0] == result["dec"][1] > 1, result
    assert result["cam"] and result["feed"] and result["open"] == 0, result


def test_network_switch_has_enough_ports(page):
    result = page.evaluate("""() => { const bad = [];
      for (const eco of ['auto', 'crestron', 'extron']) for (const mode of ['AV over IP', 'Auto']) for (const n of [1, 3, 5, 8, 14, 24]) {
        const s = blank(); P.rooms[P.cur].state = s; S = s; S.infra.eco = eco; S.routing.mode = mode;
        for (let i = 0; i < n; i++) { addSource('Room PC'); addDisplay(1); }
        S.audio.mics.push({type: 'Ceiling array', qty: 2}); routeAll(true);
        // the equipment list is read before any sketch is drawn, then the first sketch must show the same model
        const it = items().find(i => i.key === 'netsw'), m = pickOf(it)[1], sp = SPEC[m], svg = diagram();
        const ports = LAST_PORTS.length, poe = LAST_PORTS.filter(p => /PoE/.test(p.type) || /^(enc|dec|xe_|xd_)/.test(p.dev)).length;
        const tag = [eco, mode, n, m, 'x' + it.qty, ports, poe].join(' ');
        if (!(sp.ports * it.qty >= ports)) bad.push('ports: ' + tag);
        if (!(sp.poe * it.qty >= poe)) bad.push('PoE: ' + tag);
        if (!svg.includes(m)) bad.push('sketch shows another model: ' + tag);
        if (pickOf(items().find(i => i.key === 'netsw'))[1] !== m) bad.push('changes after drawing: ' + tag);
      }
      // a switch chosen by hand that is too small is flagged
      const s = blank(); P.rooms[P.cur].state = s; S = s; S.routing.mode = 'AV over IP';
      for (let i = 0; i < 8; i++) { addSource('Room PC'); addDisplay(1); } routeAll(true);
      S.picks.netsw = 'Crestron CEN-SWPOE-10';
      if (!review().some(r => /CEN-SWPOE-10.*undersized/.test(r.text.replace(/<[^>]+>/g, '')))) bad.push('small hand-picked switch not flagged');
      return bad; }""")
    assert result == [], result


def test_network_switch_covers_poe_load(page):
    """The automatic switch can power everything plugged into it, and one that cannot is flagged."""
    result = page.evaluate("""() => { const bad = [], txt = r => r.text.replace(/<[^>]+>/g, '');
      const room = (eco, n) => { const s = blank(); P.rooms[P.cur].state = s; S = s; S.infra.eco = eco; S.routing.mode = 'AV over IP';
        for (let i = 0; i < n; i++) { addSource('Room PC'); addDisplay(1); }
        S.audio.mics.push({type: 'Ceiling array', qty: 2}); routeAll(true); };
      const sw = () => items().find(i => i.key === 'netsw');
      for (const eco of ['auto', 'crestron', 'extron', 'qsys']) for (const n of [1, 3, 4, 6, 9, 12, 16, 18, 24]) {
        room(eco, n); const it = sw(), m = pickOf(it)[1], sp = SPEC[m]; diagram();
        const each = eco === 'qsys' ? 45 : 30, load = 2 * n * each, tag = [eco, n, m, 'x' + it.qty, load].join(' ');
        if (!(sp.budget * it.qty >= load)) bad.push('budget: ' + tag);
        if (eco === 'qsys' && !(sp.portw >= 45)) bad.push('PoE++ port: ' + tag);
        if (review().some(r => /undersized.*PoE/.test(txt(r)))) bad.push('automatic pick flagged: ' + tag);
        if (!/about \\d+ W/.test(it.note)) bad.push('no watts in the note: ' + tag);
      }
      // enough ports, not enough watts
      room('auto', 9); S.picks.netsw = 'Netgear GSM4230P';
      const r = review().find(r => /GSM4230P .*undersized.*W of PoE load/.test(txt(r)));
      if (!r) bad.push('hand-picked switch not flagged'); else if (!/applyGearFix/.test(fixButton(r, review()))) bad.push('no fix button');
      S.infra.midspanQty = 12; if (review().some(r => /GSM4230P .*undersized/.test(txt(r)))) bad.push('injectors not counted');
      // a custom switch
      room('auto', 9); S.picks.netsw = CUSTOM; S.custom = {netsw: {brand: 'A', model: 'B', spec: {ports: 48, poe: 48, budget: 300}}};
      const c = review().find(r => /but only 300 W of PoE budget/.test(txt(r)));
      if (!c || c.sev !== 'CRITICAL') bad.push('custom switch not flagged'); else if (!/applyGearFix/.test(fixButton(c, review()))) bad.push('no fix button for the custom switch');
      S.custom.netsw.spec.budget = 1000; if (review().some(r => /W of PoE budget/.test(txt(r)))) bad.push('big custom switch flagged');
      return bad; }""")
    assert result == [], result


def test_direct_video_runs_clear_of_every_box(page):
    """A source wired straight to a display, or over HDBaseT, is never drawn through a box it does not connect to."""
    hits = page.evaluate("""() => {
      const bad=[];
      [[10,15,60],[60,60,90],[10,60,15],[40,90,15]].forEach(([sd,d1,d2])=>[1,2,3].forEach(n=>{
        const s=blank();P.rooms[P.cur].state=s;S=s;
        for(let i=0;i<n;i++){addSource(i?"Wireless presentation":"Laptop (HDMI/USB-C)");S.sources.at(-1).dist=sd;}
        [d1,d2].forEach(d=>{addDisplay(1);S.displays.at(-1).dist=d;});
        S.audio.mics.push({type:"Gooseneck",qty:1});S.audio.program=true;S.audio.speakers="Ceiling";S.audio._spkSet=true;S.control.type="Touch panel";
        S.routing.mode="Direct connection";routeAll(true);diagram();
        const {N,routes}=LAST_LAYOUT;let seen=0;
        routes.forEach(e=>{seen++;for(let i=1;i<e.pts.length;i++){const [x0,y0]=e.pts[i-1],[x1,y1]=e.pts[i];
          Object.keys(N).forEach(k=>{const b=N[k];if(k===e.a||k===e.b||b.kind==="spk")return;const h=b.h||46;
            if(Math.max(x0,x1)>b.x+1&&Math.min(x0,x1)<b.x+b.w-1&&Math.max(y0,y1)>b.y+1&&Math.min(y0,y1)<b.y+h-1)bad.push([sd,d1,d2,n,e.a,e.b,k]);});}});
        if(!seen)bad.push("no routed lines found");
      }));
      return bad;
    }""")
    assert hits == [], hits


if __name__ == "__main__":
    with app() as page:
        test_room(page)
    with app() as page:
        test_other_routes(page)
    with app() as page:
        test_custom_routes(page)
    with app() as page:
        test_custom_route_controls(page)
    with app() as page:
        test_midspan_injectors(page)
    with app() as page:
        test_multiple_panel_locations(page)
    with app() as page:
        test_integrated_mic_speaker_sketch(page)
    with app() as page:
        test_early_mic_model_selection(page)
    with app() as page:
        test_sketch_zoom(page)
    with app() as page:
        test_mic_dropdown_matches_design(page)
    with app() as page:
        test_aec_warning_only_when_dsp_turned_off(page)
    with app() as page:
        test_mxa902_usb_interface(page)
    with app() as page:
        test_sketch_lines_are_clean(page)
    with app() as page:
        test_sketch_core_wiring_is_clear(page)
    with app() as page:
        test_sketch_network_audio_is_marked(page)
    with app() as page:
        test_sketch_extenders_do_not_stack(page)
    with app() as page:
        test_review_items_link_to_fields(page)
    with app() as page:
        test_step_checkmarks(page)
    with app() as page:
        test_phone_layout(page)
    with app() as page:
        test_cable_inventory(page)
    with app() as page:
        test_cables_between_rooms(page)
    with app() as page:
        test_equipment_matches_the_room(page)
    with app() as page:
        test_carries_audio(page)
    with app() as page:
        test_network_cameras_reach_a_computer(page)
    with app() as page:
        test_open_items_offer_gear(page)
    with app() as page:
        test_easyip_cameras_on_hdmi_offer_the_mixer(page)
    with app() as page:
        test_sketch_lines_keep_clear_of_boxes(page)
    with app() as page:
        test_custom_gear_defaults_to_source(page)
    with app() as page:
        test_soundbar_is_wired(page)
    with app() as page:
        test_analog_sources_are_wired(page)
    with app() as page:
        test_av_over_ip_everything_on_the_switch_is_encoded_or_decoded(page)
    with app() as page:
        test_direct_video_runs_clear_of_every_box(page)
    with app() as page:
        test_network_switch_has_enough_ports(page)
    with app() as page:
        test_network_switch_covers_poe_load(page)
    print("Room routing and export checks passed")
