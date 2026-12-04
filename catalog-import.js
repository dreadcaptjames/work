// AV Design Sketch — price-list importer.
// Turns a manufacturer price list (rows from .xlsx/.csv) into catalog entries the app can size and pick from.
// Works in the browser (window.CatalogImport) and in Node (module.exports) so the bundled catalogs are built with the same rules.
(function(root){
  const WORDN={one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9,ten:10,twelve:12,sixteen:16};
  const num=s=>s==null?null:(WORDN[String(s).toLowerCase()]??(isNaN(+s)?null:+s));
  const clean=s=>String(s??"").replace(/[®™\u200b\u00a0]/g," ").replace(/[®™]/g,"").replace(/\s+/g," ").trim();

  // ---- find the header row and the useful columns, whatever the sheet looks like ----
  function findColumns(rows){
    for(let r=0;r<Math.min(rows.length,40);r++){
      const h=(rows[r]||[]).map(c=>clean(c).toLowerCase());
      const idx=(...res)=>{ for(const re of res){ const i=h.findIndex(x=>re.test(x)); if(i>=0) return i; } return -1; };
      const model=idx(/^model name$/,/^model$/,/^model number$/,/^model #$/,/^part number$/,/^part ?#$/,/^sku$/);
      const desc=idx(/description\s*-\s*long/,/^long description$/,/^description$/,/^item description/,/^product description/,/description/);
      if(model>=0 && desc>=0) return {row:r,model,desc,
        brand:idx(/^manufacturer name$/,/^manufacturer$/,/^brand$/),
        cat:idx(/category/,/product line/,/^family$/),
        status:idx(/^item status$/,/^status$/),
        short:idx(/description\s*-\s*short/,/^short description$/),
        part:idx(/^part number$/,/^number$/)};
    }
    return null;
  }

  // ---- what kind of gear is it? returns an app catalog key (or several), or null to skip ----
  const SKIP=/\b(cable|cables|bracket|mounting|mount kit|back ?box|backbox|faceplate|bezel|button cap|buttons?\b.*(engrav|blank)|engrav|spool|connectors?|crimp|termination|adapter|adaptor|license|licen[sc]e|software|subscription|support plan|service|replacement|power supply|psu|demo|screen protector|lens|trim ring|grille|blank plate|blank panel|false faceplate|rack shelf|rack ear|tool|labels?|kit for|plenum kit|carrying case|charging station|battery|antenna|remote control|ir remote|tile bridge|back can|retrofit|keystone|patch cord|wall ?plate cover|surface mount box|sensor|occupancy|shade|drape|thermostat|lighting|dimmer|keypad demo|cevo|horizon|cameo|zum|infinet|cresnet distribution|clw|clk|gls-)\b/i;
  function classify(brand,model,desc,code){
    const m=clean(model), d=clean(desc), t=(m+" "+d), T=t.toLowerCase(), c=clean(code).toLowerCase();
    const kit=/\bkit\b/i.test(m) && !/extender|transmitter|receiver|switcher/i.test(d);
    const head=d.split(/\s(for|with|w\/)\s/i)[0];
    if((SKIP.test(head)&&!/cable management system/i.test(head))||/module|retractor|cloak|spacer/i.test(m+" "+head)||/government version|home os|call for quote|housing|template|grilles?\b|license key|upgrade$/i.test(d)) return null;
    if(c){ const r=byCategory(c,m,d); if(r!==undefined) return r; }
    if(/punch ?down|lampcord|lamp cord|shelf|power module|lid tray|front panel controller|\bvga\b/i.test(t)) return null;
    if(/^UC-(BRKT|SB2-TTK)|mic(rophone)? pod|\bkit\b/i.test(m+" "+d)&&/^(UC-|CCS-)/i.test(m)) return null;
    if(/^UC-B\d|conference (system|solution)/i.test(m+" "+d)) return ["vc_teams"];
    if(/^UC-SB|video ?bar|video soundbar/i.test(m+" "+d)) return ["cam_bar"];
    if(/^(CLK|CLW|CBL|CCR-|SPKA|GL|SW-|C2N|TSW-.*-?KIT|CCR |IR |PI \d|AMK)/i.test(m)||/\bIPCP (Q|A)\b|\b(MA 70|SA)$|with Lin|LinkLicense/i.test(m)) return null;
    if(kit) return null;
    // network AV
    if(/(network av|av-over-ip|av over ip|streaming).*(encoder\/decoder|encoder and decoder)/i.test(d)) return ["avoip_enc","avoip_dec"];
    if(/(network av|av-over-ip|av over ip|nav e\b|streaming av).*encoder|encoder.*(network av|av-over-ip|over ip)/i.test(d) && !/audio-over-ip|audio over ip/i.test(d)) return ["avoip_enc"];
    if(/(network av|av-over-ip|av over ip|streaming av).*decoder|decoder.*(network av|av-over-ip|over ip)/i.test(d) && !/audio-over-ip|audio over ip/i.test(d)) return ["avoip_dec"];
    if(/av-over-ip switcher|av over ip switcher/i.test(d)) return ["avoip_enc"];
    if(/digital (signal|matrix) processor|\bprodsp\b|\bdsp\b|audio processor/i.test(d) && !/expansion|interface/i.test(d)) return /(\d+)x(\d+)/.test(d)&&+RegExp.$1>=12?["dsp_open"]:["dsp_small"];
    if(/\bencoder\b/i.test(d)&&/hdmi|video|av over ip|network av|4k/i.test(d)&&!/audio|decoder/i.test(d)) return ["avoip_enc"];
    if(/\bdecoder\b/i.test(d)&&/hdmi|video|av over ip|network av|4k/i.test(d)&&!/audio|encoder/i.test(d)) return ["avoip_dec"];
    // distribution amps (video)
    if(/distribution amplifier/i.test(d) && /(hdmi|4k|8k|dtp|hdbaset|displayport)/i.test(d) && !/audio (de-)?embedder/i.test(d)) return ["da"];
    // matrix / presentation / AV switchers
    if(/presentation (system|switcher|matrix)|scaling (presentation )?switcher|seamless (scaling )?switcher|scaler with|four input .*scaler|input 4k\/60 scaler|digitalmedia presentation/i.test(d) || /^(in1[68]\d\d|dtp3? crosspoint|dmps)/i.test(m)) return /matrix|crosspoint/i.test(t)?["pres_sw"]:["pres_sw"];
    if(/usb/i.test(d)&&/switcher/i.test(d)) return null;
    if(/matrix switcher|digital matrix|\bdxp\b|^dm-md|^xtp ii crosspoint \d+ frame|modular digital matrix/i.test(t) && !/board|power supply|blank/i.test(d)) return ["matrix"];
    if(/(av|hdmi) switcher|auto-?switcher|input (4k\/60 )?hdmi switcher|\bsw\d+ hd\b|^hd-md\d/i.test(t) && !/(usb|vga|sdi|audio)\b.*switcher$/i.test(d) && !/transmitter|receiver|extender/i.test(d)) return ["av_sw"];
    // HDBaseT / DTP / DM extension
    const ext=/(twisted pair|catx|hdbaset|\bdtp\d?\b|\bxtp\b|digitalmedia 8g|dm 8g|dm essentials|signal extension)/i.test(t);
    if(ext && /transmitter|\btx\b/i.test(t) && !/receiver/i.test(d)) return ["hdbt_tx"];
    if(ext && /receiver|\brx\b/i.test(t)) return ["hdbt_rx"];
    if(/^hd-ext|extender/i.test(m) && /hdmi/i.test(d)) return ["hdbt_tx"];
    // USB extension
    if(/usb/i.test(d) && /(extender|over (catx|network|twisted pair)|usb .* (transmitter|receiver)|5gbps (transmitter|receiver))/i.test(d)) return ["usb_ext"];
    // audio
    if(/amp(lifier)?\b|\bamp,/i.test(d) && !/distribution|pre-?amp|summing|embedder/i.test(d) && /watt|\bw\b|\d\s?w\b|channel|ch\b/i.test(d)) return ["amp"];
    if(/(in-?ceiling|ceiling (tile )?(loud)?speaker|ceiling spkrs?)/i.test(d) && !/subwoofer/i.test(d)) return ["spk_ceiling"];
    if(/pendant|surface mount .*speaker|on-wall speaker|wall (mount )?speaker|sound ?bar/i.test(d)) return ["spk_wall"];
    if(/microphone|mic pod/i.test(d) && /ceiling/i.test(d)) return ["mic_ceiling"];
    if(/dante audio interface|audio-over-ip (converter|wall plate)/i.test(d)) return null;
    // cameras
    if(/ptz camera|intelligent ptz|camera.*optical zoom/i.test(d) && !/remote|bracket|mount/i.test(d)) return /speaker tracking|intelligent|auto/i.test(d)?["cam_intel"]:["cam_ptz"];
    if(/collaboration camera|conference camera|usb camera/i.test(d)) return ["cam_fixed"];
    // control
    if(/touch ?panel|touchlink|touch screen/i.test(d) && !/scheduling|retrofit|protector|kit/i.test(d)) return ["touch"];
    if(/scheduling (panel|touch)|room scheduling/i.test(t)) return ["scheduler"];
    if(/control (system|processor)|automation controller|ip link.*processor|ipcp pro/i.test(d) && !/home os|crestron home|expansion|module|i\/o extender|interface/i.test(d)) return ["processor"];
    if(/media presentation controller|medialink|button panel|keypad/i.test(d) && !/blank|engrav|label|demo/i.test(d)) return ["keypad"];
    // network
    if(/(port|ports).*(switch)|network switch|managed switch/i.test(d) && !/power supply/i.test(d)) return ["avoip_switch"];
    // wireless presentation / UC
    if(/airmedia|sharelink|wireless presentation|collaboration system/i.test(d) && /receiver|system|gateway|\bpresentation\b/i.test(d) && !/adaptor|endpoint|cradle/i.test(d)) return ["wireless"];
    if(/fliptop|table ?box|cable cubby|cable management system/i.test(d)) return ["tableinput"];
    return null;
  }

  // manufacturer category column (Biamp-style lists): undefined = no opinion, fall through to the description rules
  function byCategory(c,m,d){
    const t=m+" "+d;
    if(/processor/i.test(d)&&!/expander|\bcard\b/i.test(d)) return undefined;
    if(/paging|pskit/i.test(m+" "+d)) return null;
    if(/bundle|room solutions|accessor|mount|bracket|cabl|software|spare|kit|emitter|masking|subwoofer|outdoor|horn|stage monitor|paging|messaging|audience|expander|expansion|i\/o card|ex-mod|connection port|other|3rd party|monitors \/ controllers/.test(c)) return null;
    if(/fixed i\/o dsp|configurable i\/o dsp/.test(c)) return ["dsp_open"];
    if(/conferencing hub/.test(c)) return /hub/i.test(d)?["dsp_small"]:null;
    if(/^amplifiers?$|mixer-amplifier|audio outputs/.test(c)) return /watt/i.test(d)&&!/module|card/i.test(t)?["amp"]:null;
    if(/^(loudspeakers?, )?ceiling|ceiling loudspeaker/.test(c)) return ["spk_ceiling"];
    if(/column|line source|vertical array|steerable/.test(c)) return ["spk_line"];
    if(/loudspeaker/.test(c)&&/ceiling|in-ceiling|pendant/i.test(d)&&!/surface/i.test(d)) return /pendant/i.test(d)?["spk_wall"]:["spk_ceiling"];
    if(/point source|vertical array|column/.test(c)) return ["spk_line"];
    if(/loudspeaker|soundbars?$/.test(c)) return /video bar/i.test(d)?["cam_bar"]:/speaker|loudspeaker|full-range|2-way|two-way/i.test(d)&&!/audio bar|conferencing (audio|speaker) bar/i.test(d)?["spk_wall"]:null;
    if(/microphone|ceiling microphone|tabletop microphone/.test(c)&&/conduit|connection box|mount|adapter|bracket|plenum attachment/i.test(d)) return null;
    if(/base unit/.test(c)||/conferencing hub and microphone/i.test(d)) return ["dsp_small"];
    if(/microphone/.test(c)) return /ceiling|pendant|tile/i.test(d)?["mic_ceiling"]:/tabletop/i.test(d)?["mic_table"]:/gooseneck/i.test(d)&&!/paging/i.test(d)?["mic_goose"]:null;
    if(/network switch/.test(c)) return ["avoip_switch"];
    if(/wireless presentation/.test(c)) return /wireless presentation/i.test(d)?["wireless"]:null;
    if(/conferencing bar/.test(c)) return /video bar/i.test(d)?["cam_bar"]:null;
    if(/conferencing camera|^camera$/.test(c)) return /kit/i.test(t)?null:["cam_fixed"];
    if(/touch panel$|touch panels/.test(c)) return /evoko|room manager|desk manager/i.test(t)?(/room|naso|liso/i.test(t)?["scheduler"]:null):["touch"];
    if(/control pads?$/.test(c)) return /control pad/i.test(d)?["keypad"]:null;
    if(/uc compute|compute device/.test(c)) return /lenovo|compute/i.test(t)&&!/android|hub/i.test(d)?["vc_compute"]:null;
    if(/video encoders? and decoders?/.test(c)) return /decoder/i.test(d)?["avoip_dec"]:["avoip_enc"];
    return undefined; }
  // ---- what can it do? pulled from the model name and description ----
  function specs(cat,model,desc){
    const m=clean(model), d=clean(desc), t=m+" "+d, sp={};
    const xy=t.match(/\b(\d{1,2})\s?x\s?(\d{1,2})\b/i);
    const ins=d.match(/\b(\w+)[- ]input\b/i), outs=d.match(/\b(\w+)[- ]output\b/i);
    if(["av_sw","pres_sw","matrix","da"].includes(cat)){
      let i=xy?+xy[1]:num(ins&&ins[1]), o=xy?+xy[2]:num(outs&&outs[1]);
      const r=t.match(/\b1:(\d+)\b/); if(r){ i=1; o=+r[1]; }
      const sw=m.match(/\bSW(\d+)\b/i); if(sw&&!i){ i=+sw[1]; o=1; }
      const da=m.match(/\bDA(\d+)\b/i); if(cat==="da"&&da){ i=1; o=+da[1]; }
      const inn=m.match(/^IN1[68]0(\d)/i); if(inn&&!i){ i=+inn[1]; o=o||1; }
      const dxp=m.match(/^DXP (\d+)/i); if(dxp&&!xy){ const s=dxp[1]; if(s.length===2){i=+s[0];o=+s[1];} else if(s.length===4){i=+s.slice(0,2);o=+s.slice(2);} else if(s.length===3){i=+s.slice(0,2);o=+s[2];} }
      const xc=m.match(/crosspoint (\d)(\d)(\d)?\b/i); if(xc&&!xy){ i=+xc[1]; o=+xc[2]; }
      if(cat==="pres_sw"&&i&&!o) o=1; if(cat==="av_sw"&&i&&!o) o=1;
      if(i) sp.in=i; if(o) sp.out=o;
      if(/\b(dtp\d?|hdbaset|xtp|dm 8g|digitalmedia 8g|catx)\b.*(out|output)|di\/do|\bdo\b|dtp extension|reversible dtp3/i.test(t)) sp.hdbt=true;
      if(/audio output|audio outputs|de-?embed|preamp output|amp\b|watt/i.test(d)) sp.aout=true;
    }
    if(cat==="amp"){
      const ch=d.match(/\b(\w+)[- ](channel|ch)\b/i), n=num(ch&&ch[1])||1;
      const per=d.match(/(\d[\d,]*)\s?w(atts?)?\s?(\/|per)\s?ch/i), w=d.match(/(\d[\d,]*)\s?w(atts?)?\b/i);
      const bridge=d.match(/(\d+)\/(\d+)\s?watts/i);
      const xw=d.match(/(\d+)\s?x\s?(\d+)\s?w(atts?)?/i), hy=d.match(/(\d[\d,]*)-watt/i);
      const vm=m.match(/\b(\d{3,4})\.(\d)M?\b/);
      let tot=null; if(vm) tot=+vm[1]; else if(xw) tot=+xw[1]*+xw[2]; else if(hy) tot=+hy[1].replace(/,/g,""); else if(per) tot=+per[1].replace(/,/g,"")*n; else if(bridge) tot=+bridge[1]*n; else if(w){ const v=+w[1].replace(/,/g,""); tot=/x-series|flexible output/i.test(d)&&!/channel/i.test(d)?v:(/channel|ch\b/i.test(d)?v*n:v); }
      if(tot) sp.w=tot; sp.ch=n; if(/dante/i.test(d)) sp.net="Dante"; else if(/\bAVB\b/.test(d)) sp.net="V";
    }
    if(cat==="dsp_open"||cat==="dsp_small"){ if(xy){ sp.ain=+xy[1]; sp.aout=+xy[2]; }
      const ai=d.match(/(\d+) analog inputs?/i), ao=d.match(/(\d+) analog outputs?/i); if(ai) sp.ain=+ai[1]; if(ao) sp.aout=+ao[1];
      if(/\b(CI|VT4?)$/.test(m)) sp.aec=Math.min(sp.ain||8,12); if(/\baec\b|echo/i.test(d)||/\bC\b/.test(m.replace(/^DMP \d+ /,""))) sp.aec=sp.ain?Math.min(sp.ain,8):4; if(/dante|\bAT\b/i.test(t)) sp.net="Dante"; if(/\bAVB\b/.test(t)) sp.net=(/dante|\bDAN\b/i.test(t)?"D":"")+"V"; }
    if(/^mic_/.test(cat)){ if(/dante/i.test(d)) sp.net="D"; else if(/\bAVB\b/.test(d)) sp.net="V"; }
    if(cat==="avoip_switch"){ const p=d.match(/(\d+)[- ]port/i); if(p) sp.ports=Math.max(1,+p[1]-2); if(/poe/i.test(d)) sp.poe=true; }
    if(cat==="cam_ptz"||cat==="cam_intel"){ const z=d.match(/(\d+)x optical zoom/i); if(z) sp.zoom=+z[1]; if(/hdbaset|hdbt/i.test(t)) sp.hdbt=true; }
    if(cat==="usb_bridge"||cat==="mic_ceiling"){ if(/dante/i.test(d)) sp.net="Dante"; }
    return sp;
  }
  // room-size fit from capacity
  function tiers(cat,sp){
    const big=Math.max(sp.in||0,sp.out||0,sp.ain||0,sp.ports||0);
    if(["av_sw","pres_sw","matrix","dsp_open","dsp_small","avoip_switch"].includes(cat)&&big) return big<=4?"s":big<=8?"sm":big<=12?"ml":"l";
    if(cat==="amp"&&sp.w) return sp.w<=200?"s":sp.w<=600?"sm":sp.w<=1200?"ml":"l";
    if(cat==="touch"){ return "sml"; }
    if(cat==="spk_line") return "ml";
    return "sml";
  }
  // collapse colour / region / packaging variants into one product
  function baseModel(m){
    return clean(m).replace(/-[BW]-S$/i,"").replace(/-(EACH\+?|PAIR)$/i,"").replace(/(-[BW](LK|HT)?-T|-[BW]-T)$/i,"").replace(/-(1G|2G)-[BW](-T)?$/i,"").replace(/-(B|W|BLK|WHT|AL|GV|I|TAA)$/i,"").replace(/-(B|W)$/i,"").replace(/\s+(BLACK|WHITE|BLK|WHT)$/i,"").trim();
  }
  const ECO={crestron:"crestron",extron:"extron",kramer:"kramer",atlona:"atlona","q-sys":"qsys",qsc:"qsys",biamp:"*",shure:"*"};

  // rows: array of arrays (one sheet) — returns {brand, products:[{b,m,d,cats,spec,tiers,eco}], skipped, total}
  function importRows(rows,brandHint){
    const col=findColumns(rows); if(!col) return {error:"Couldn't find Model and Description columns in this sheet."};
    // category column: the candidate with the most distinct values (lists label it differently)
    { const h=(rows[col.row]||[]).map(x=>clean(x).toLowerCase()); const cands=h.map((x,i)=>/category|other description|product line|product type|family/.test(x)?i:-1).filter(i=>i>=0);
      let best=-1,bn=0; cands.forEach(i=>{ const n=new Set(rows.slice(col.row+1).map(r=>clean((r||[])[i]))).size; if(n>bn&&n<400){ bn=n; best=i; } }); if(best>=0) col.cat=best; }
    // part-number-only lists (e.g. 900.0040): the short description carries the product name
    if(col.short>=0){ const smp=rows.slice(col.row+1,col.row+80).map(r=>clean((r||[])[col.model])).filter(Boolean);
      if(smp.length && smp.filter(v=>/^[\d.\-]+$/.test(v)).length/smp.length>0.6){ col.model=col.short; col.short=-1; } }
    const out=new Map(), all=new Set(); let total=0, skipped=0, brand=brandHint||"";
    for(let r=col.row+1;r<rows.length;r++){
      const row=rows[r]||[]; const mdl=clean(row[col.model]); if(!mdl) continue; total++; all.add(mdl);
      if(col.status>=0 && row[col.status] && !/current|active|available/i.test(row[col.status])) { skipped++; continue; }
      const b=clean(col.brand>=0&&row[col.brand]?row[col.brand]:brandHint)||"Unknown"; brand=brand||b;
      let d=clean(row[col.desc]); const sh=clean(col.short>=0?row[col.short]:""); if(!d||d.length<22||/^standard model$/i.test(d)) d=(sh&&sh.length>d.length?sh:d)||sh;
      const cats=classify(b,mdl,d,col.cat>=0?row[col.cat]:""); if(!cats){ skipped++; continue; }
      const m=/crestron/i.test(b)?baseModel(mdl):mdl.replace(/\s+(BLACK|WHITE)$/i,"").replace(/^Biamp\s+/i,"");
      const key=b.toLowerCase()+"|"+m.toLowerCase(); if(out.has(key)) continue;
      const sp=specs(cats[0],m,d);
      out.set(key,{b,m,d:d.replace(/,? (Black|White)( Textured)?$/i,"").slice(0,110),cats,spec:sp,tiers:tiers(cats[0],sp),eco:ECO[b.toLowerCase()]||"*"});
    }
    return {brand,products:[...out.values()],all:[...all],skipped,total};
  }
  // whole workbook: [{name,rows}] — uses the first sheet that has Model + Description columns
  function importWorkbook(sheets,brandHint){
    let best=null; for(const s of sheets){ const r=importRows(s.rows,brandHint); if(!r.error && (!best||r.products.length>best.products.length)) best={...r,sheet:s.name}; }
    return best||{error:"No sheet with Model and Description columns was found."};
  }
  const api={importRows,importWorkbook,classify,specs,baseModel};
  if(typeof module!=="undefined"&&module.exports) module.exports=api; else root.CatalogImport=api;
})(this);
