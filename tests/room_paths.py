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
    assert check("items().some(it=>it.role==='SDI to USB capture')")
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
    assert page.evaluate("signalGraph().E.some(e=>e.a.startsWith('x_') && e.b==='proc' && e.k==='control')")
    assert page.evaluate("document.querySelector('.custom-routes') !== null")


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
        test_review_items_link_to_fields(page)
    with app() as page:
        test_step_checkmarks(page)
    with app() as page:
        test_phone_layout(page)
    print("Room routing and export checks passed")
