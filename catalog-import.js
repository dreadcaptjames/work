// AV Design Sketch — price-list importer.
// Turns a manufacturer price list (rows from .xlsx/.csv) into catalog entries the app can size and pick from.
// Works in the browser (window.CatalogImport) and in Node (module.exports) so the bundled catalogs are built with the same rules.
(function(root){
  const WORDN={one:1,two:2,three:3,four:4,five:5,six:6,seven:7,eight:8,nine:9,ten:10,twelve:12,sixteen:16};
  const num=s=>s==null?null:(WORDN[String(s).toLowerCase()]??(isNaN(+s)?null:+s));
  const clean=s=>String(s??"").replace(/[®™\u200b\u00a0]/g," ").replace(/[®™]/g,"").replace(/\s+/g," ").trim();

  // ---- work out what each column is, from its header AND its contents ----
  const isNum=v=>/^\$?\s?[\d,]+(\.\d+)?$/.test(v), isPart=v=>/^[\d.\-\/]{4,}$/.test(v);
  const modelLike=v=>v.length>=2&&v.length<=34&&/\d/.test(v)&&/[A-Za-z]/.test(v)&&(v.match(/ /g)||[]).length<=4&&!/[.!?]$/.test(v)&&!/\b(with|for|and|the)\b/i.test(v);
  const HINT={
    model:[[/^model( name| number| #)?$/,7],[/^(product|item) name$/,5],[/model/,4],[/^(part|item|catalog)( number| #|no\.?)?$|^sku$|^p\/?n$/,3],[/short description|^name$/,2]],
    desc:[[/description\s*-\s*long|^long description$/,7],[/^(product |item )?description$/,6],[/description|details|features/,4]],
    short:[[/description\s*-\s*short|^short description$/,6],[/short|^name$/,3]],
    cat:[[/manufacturer'?s? category|^category$|product category/,5],[/category|product (line|type|group)|^family$|^type$|^group$|other description|class/,4]],
    status:[[/status|availability|lifecycle/,6]],
    brand:[[/^manufacturer( name)?$|^brand$|^vendor$|^make$/,6]]};
  const hint=(role,h)=>{ for(const [re,w] of HINT[role]) if(re.test(h)) return w; return 0; };
  function headerRow(rows){
    let best=-1,bs=-1;
    for(let r=0;r<Math.min(rows.length,50);r++){ const row=(rows[r]||[]).map(clean), f=row.filter(Boolean); if(f.length<2) continue;
      const txt=f.filter(v=>!isNum(v)&&v.length<45).length, below=rows.slice(r+1,r+6).filter(x=>(x||[]).filter(c=>clean(c)).length>=Math.min(2,f.length)).length;
      const kw=row.filter(h=>/model|part|description|sku|item|product|category|price|msrp/i.test(h)).length;
      const sc=txt+kw*3+below; if(below>=3&&sc>bs){ bs=sc; best=r; } }
    return best; }
  function analyzeSheet(rows){
    const hr=headerRow(rows); if(hr<0) return null;
    const head=(rows[hr]||[]).map(x=>clean(x).toLowerCase()), n=Math.max(...rows.slice(hr,hr+200).map(r=>(r||[]).length),head.length);
    const data=rows.slice(hr+1,hr+601).filter(r=>(r||[]).filter(c=>clean(c)).length>=2);
    const prof=[]; for(let i=0;i<n;i++){ const v=data.map(r=>clean((r||[])[i])).filter(Boolean); const k=v.length||1, u=new Set(v).size;
      prof.push({i,h:head[i]||"",fill:v.length/(data.length||1),len:v.reduce((a,x)=>a+x.length,0)/k,uniq:u/k,distinct:u,
        formula:v.filter(x=>/^=/.test(x)).length/k, price:/price|msrp|cost|\$|dealer|map\b|discount|net\b/i.test(head[i]||"")?1:0,
        model:v.filter(modelLike).length/k,num:v.filter(isNum).length/k,part:v.filter(isPart).length/k,
        stat:v.filter(x=>/^(active|current|available|discontinued|eol|end of life|obsolete|inactive|new|coming soon|limited)/i.test(x)).length/k}); }
    const score={
      model:c=>hint("model",c.h)+c.model*5+c.uniq*2-c.part*4-(c.len>40?4:0)-c.num*5+(c.fill>.8?1:0),
      desc:c=>hint("desc",c.h)+Math.min(c.len/30,2.5)*2+c.uniq-c.num*5-(c.len<12?3:0),
      cat:c=>hint("cat",c.h)+(c.distinct>=3&&c.distinct<=300&&c.uniq<.35&&c.len>3&&c.num<.2?3+Math.min(c.distinct/15,3):-2),
      status:c=>hint("status",c.h)+c.stat*5-(c.stat<.3?3:0),
      brand:c=>hint("brand",c.h)+(c.distinct<=6&&c.num<.1&&c.len>2&&c.len<30&&c.fill>.8?1:-3)};
    prof.forEach(c=>{ if(c.formula>.3||c.price) c.fill=0; });
    const used=new Set(), pick=(role,min)=>{ let b=null,bs=min; prof.forEach(c=>{ if(used.has(c.i)||c.fill<.2) return; const v=score[role](c); if(v>bs){ bs=v; b=c; } }); if(b) used.add(b.i); return b?b.i:-1; };
    const map={row:hr}; map.model=pick("model",2); map.desc=pick("desc",2); map.status=pick("status",3); map.brand=pick("brand",3); map.cat=pick("cat",2);
    // a second description-like column (short name / short description)
    { let b=-1,bs=1; prof.forEach(c=>{ if(used.has(c.i)||c.fill<.2) return; const v=hint("short",c.h)+Math.min(c.len/30,2)-c.num*5-c.part*3; if(v>bs){ bs=v; b=c.i; } }); map.short=b; if(b>=0) used.add(b); }
    // the "model" column is only part numbers and a product-name column exists → use the name
    const pm=prof[map.model]; if(map.model<0||(pm&&pm.part>.6)){ const alt=prof.filter(c=>c.i!==map.desc&&c.model>.4&&c.part<.3&&c.uniq>.5).sort((x,y)=>(hint("model",y.h)+y.model*3)-(hint("model",x.h)+x.model*3))[0];
      if(alt){ if(map.short===alt.i) map.short=-1; map.part=map.model; map.model=alt.i; } }
    if(map.model<0||map.desc<0) return null;
    map.headers=head; map.confidence=Math.round(Math.min(1,(score.model(prof[map.model])+score.desc(prof[map.desc]))/16)*100);
    return map; }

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
    if(/video ?bar/i.test(d)&&/\bmount\b|bundle|in a box|conference room kit/i.test(d)) return null; // mounts and bundles aren't the bar
    if(/^UC-SB|video ?bar|video soundbar/i.test(m+" "+d)) return ["cam_bar"];
    if(/^(CLK|CLW|CBL|CCR-|SPKA|GL|SW-|C2N|TSW-.*-?KIT|CCR |IR |PI \d|AMK)/i.test(m)||/\bIPCP (Q|A)\b|\b(MA 70|SA)$|with Lin|LinkLicense/i.test(m)) return null;
    if(kit) return null;
    if(/\b(tote )?bag\b|\bcover\b|transporter|\bstand\b|pole\b|access point/i.test(d.split(/\s(for|with)\s/i)[0])) return null; // bags, covers, stands, poles, wireless access points
    if(/^(FOX|eLink)\b/i.test(m)||/fiber optic|wireless (transmitter|receiver) for hdmi/i.test(d)) return null; // fiber / wireless links aren't modelled by the sketch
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
    // plain-language fallbacks for lists from any brand
    const xy=t.match(/\b(\d{1,2})\s?x\s?(\d{1,2})\b/);
    if(/\bswitcher\b/i.test(d)&&/hdmi|4k|8k|video|displayport|usb-c/i.test(d)) return xy&&+xy[2]>1&&+xy[1]>1?(+xy[2]>=4||/matrix/i.test(d)?["matrix"]:["av_sw"]):["av_sw"];
    if(/\bmatrix\b/i.test(d)&&/hdmi|video|4k/i.test(d)) return ["matrix"];
    if(/fiber|fibre|\bFOX/i.test(t)||/service|remote control|\bremote\b|license|subscription|\bpod\b|sam-/i.test(t)) return undefined;
    if(/(extender|transmitter|receiver)/i.test(d)&&/hdmi|video|4k/i.test(d)) return /receiver|\brx\b/i.test(t)?["hdbt_rx"]:["hdbt_tx"];
    if(/\b(loud)?speakers?\b/i.test(d)&&!/cable|wire|bracket|grille|outdoor|landscape/i.test(d)) return /ceiling/i.test(d)?["spk_ceiling"]:/column|line array|array/i.test(d)?["spk_line"]:["spk_wall"];
    if(/microphone/i.test(d)) return /ceiling|pendant/i.test(d)?["mic_ceiling"]:/gooseneck/i.test(d)?["mic_goose"]:/wireless|receiver|handheld|bodypack/i.test(d)?["mic_wireless"]:/table|boundary/i.test(d)?["mic_table"]:undefined;
    if(/\bcamera\b/i.test(d)) return /ptz|pan.?tilt|optical zoom/i.test(d)?["cam_ptz"]:["cam_fixed"];
    if(/\b(projector)\b/i.test(d)&&!/mount|lamp|lens|screen/i.test(d)) return ["projector"];
    if(/\b(display|monitor)\b/i.test(d)&&/\d{2}["”]|\d{2}[- ]?in(ch)?\b|4k|uhd/i.test(d)&&!/mount|cart|stand|wall plate/i.test(d)) return ["panel"];
    return undefined;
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
    if(/^(loudspeakers?, )?ceiling|ceiling (loud)?speaker/.test(c)) return /speaker|two-way|2-way|full.range|woofer|70 ?v/i.test(d)?["spk_ceiling"]:undefined;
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
    // section headings / categories in plain words
    if(/switcher|matrix|extender|transmitter|receiver|amplifier|speaker|microphone|camera|processor|touch ?panel|keypad|display|projector/.test(c)) return undefined;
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
  const SKIP_SHEET=/instruction|read ?me|notes?$|terms|cover|legend|index|contents|discontinued|eol|change ?log/i;
  const DEAD=/discontinu|^eol|end of life|obsolete|inactive|not available|no longer/i;
  // rows: one sheet. map: optional column override (from the review screen). Returns products + rows it couldn't place.
  function importRows(rows,brandHint,map){
    map=map||analyzeSheet(rows); if(!map) return {error:"Couldn't find a model column and a description column in this sheet."};
    const out=new Map(), all=new Set(), unknown=[], seenU=new Set(); let total=0, skipped=0, dead=0, brand=brandHint||"", section="";
    const g=(row,i)=>i>=0?clean(row[i]):"";
    for(let r=map.row+1;r<rows.length;r++){
      const row=rows[r]||[], filled=row.map(clean).filter(Boolean), mdl=g(row,map.model);
      // section headings inside the sheet ("SWITCHERS", "Ceiling Speakers") become the category for the rows under them
      if(filled.length && filled.length<=2 && (!mdl||!modelLike(mdl)) && !g(row,map.desc)){ const t=filled[0]; if(t.length<60&&!isNum(t)) section=t; continue; }
      if(!mdl||mdl.toLowerCase()===(map.headers[map.model]||"")) continue; total++; all.add(mdl);
      if(map.status>=0 && DEAD.test(g(row,map.status))){ dead++; continue; }
      let b=clean(map.brand>=0&&g(row,map.brand)?g(row,map.brand):brandHint)||"Unknown"; if(brandHint&&b.toLowerCase().startsWith(brandHint.toLowerCase().split(" ")[0])) b=brandHint; brand=brand||b;
      let d=g(row,map.desc); const sh=g(row,map.short); if(!d||d.length<22||/^standard model$/i.test(d)) d=(sh&&sh.length>d.length?sh:d)||sh;
      if(sh&&d!==sh&&sh.length<60&&!d.toLowerCase().includes(sh.toLowerCase())&&!/^[\d.\-]+$/.test(sh)) d=d.length<50?sh+" — "+d:d;
      const code=g(row,map.cat)||section;
      const cats=classify(b,mdl,d,code);
      const m=/crestron/i.test(b)?baseModel(mdl):mdl.replace(/\s+(BLACK|WHITE)$/i,"").replace(new RegExp("^"+b.replace(/[^\w]/g,".")+"\\s+","i"),"");
      if(!cats){ skipped++;
        if(cats===undefined&&!/outlet|faceplate|plate\b|cover|button|engrav|cradle|accessory|kit\b|mount|grommet|monitoring|warranty/i.test(d+" "+m)&&!/accessor|spare|mount|cabl|software|licen|bundle|kit/i.test(code+" "+m)&&d.length>8&&!seenU.has(m.toLowerCase())){ seenU.add(m.toLowerCase()); unknown.push({b,m,d:d.slice(0,110),code}); }
        continue; }
      const key=b.toLowerCase()+"|"+m.toLowerCase(); if(out.has(key)) continue;
      const sp=specs(cats[0],m,d);
      if(cats[0]==="av_sw"&&sp.in>1&&sp.out>1&&!cats.includes("matrix")) cats.push("matrix"); // multi-output AV switchers route independently: offer them as matrices too
      out.set(key,{b,m,d:d.replace(/,? (Black|White)( Textured)?$/i,"").slice(0,110),cats,spec:sp,tiers:tiers(cats[0],sp),eco:ECO[b.toLowerCase()]||"*"});
    }
    return {brand,products:[...out.values()],all:[...all],unknown,skipped,dead,total,map};
  }
  // a product the user placed by hand on the review screen
  function makeProduct(b,m,d,cat){ const sp=specs(cat,m,d); return {b,m,d,cats:[cat],spec:sp,tiers:tiers(cat,sp),eco:ECO[b.toLowerCase()]||"*"}; }
  // whole workbook: [{name,rows}] — reads every sheet that looks like a product list and merges them
  function importWorkbook(sheets,brandHint,maps){
    const res=[]; sheets.forEach((s,i)=>{ if(SKIP_SHEET.test(s.name)&&sheets.length>1&&!(maps&&maps[i])) return;
      const r=importRows(s.rows,brandHint,maps&&maps[i]); if(!r.error&&(r.products.length>=3||(maps&&maps[i]))) res.push({...r,sheet:s.name,index:i}); });
    if(!res.length) return {error:"None of the sheets looked like a product list (a column of model numbers next to a column of descriptions)."};
    const seen=new Set(), products=[], unknown=[], all=new Set();
    res.forEach(r=>{ r.products.forEach(p=>{ const k=p.b+"|"+p.m; if(!seen.has(k)){ seen.add(k); products.push(p); } }); r.all.forEach(x=>all.add(x)); unknown.push(...r.unknown); });
    const brands={}; products.forEach(p=>brands[p.b]=(brands[p.b]||0)+1);
    return {brand:Object.entries(brands).sort((a,b)=>b[1]-a[1])[0]?.[0]||brandHint,products,all:[...all],unknown:unknown.filter(u=>!seen.has(u.b+"|"+u.m)),
      total:res.reduce((a,r)=>a+r.total,0),skipped:res.reduce((a,r)=>a+r.skipped,0),dead:res.reduce((a,r)=>a+r.dead,0),
      sheets:res.map(r=>({name:r.sheet,index:r.index,map:r.map,count:r.products.length,rows:r.total}))};
  }
  // ---- PDF price lists: rebuild table rows from positioned text ----
  // pages: [[{str,x,y,w}]] with y measured from the top of the page. Returns rows like a spreadsheet sheet.
  function pdfToRows(pages){
    const lines=[];
    pages.forEach((items,pi)=>{
      const it=items.filter(o=>o.str&&o.str.trim()).sort((a,b)=>a.y-b.y||a.x-b.x); let cur=null;
      it.forEach(o=>{ if(!cur||Math.abs(o.y-cur.y)>3){ cur={page:pi,y:o.y,items:[]}; lines.push(cur); } cur.items.push(o); });
    });
    lines.forEach(l=>{ l.items.sort((a,b)=>a.x-b.x); const cells=[]; l.items.forEach(o=>{ const c=cells[cells.length-1], gap=c?o.x-c.x2:99, h=Math.max(4,(o.h||8));
        if(c&&gap<h*0.9) { c.text+=(gap>h*0.15?" ":"")+o.str; c.x2=Math.max(c.x2,o.x+(o.w||0)); } else cells.push({x:o.x,x2:o.x+(o.w||o.str.length*4),text:o.str}); });
      l.cells=cells.map(c=>({...c,text:clean(c.text)})).filter(c=>c.text); l.key=l.cells.map(c=>c.text).join(" ").toLowerCase(); });
    // page headers/footers repeat on most pages; page numbers vary — drop both
    const np=pages.length, freq={}; lines.forEach(l=>{ freq[l.key]=(freq[l.key]||new Set()).add(l.page); });
    const body=lines.filter(l=>l.cells.length&&!/^(page )?\d+( of \d+)?$/i.test(l.key)&&!(np>=3&&freq[l.key].size>=np*0.6&&l.cells.length<3));
    // column anchors: left edges that many multi-cell lines share
    const multi=body.filter(l=>l.cells.length>=3), hist={};
    multi.forEach(l=>l.cells.forEach(c=>{ const b=Math.round(c.x/6); hist[b]=(hist[b]||0)+1; }));
    const need=Math.max(3,multi.length*0.12); let anchors=Object.entries(hist).filter(([,n])=>n>=need).map(([b])=>+b*6).sort((a,b)=>a-b);
    anchors=anchors.filter((a,i)=>i===0||a-anchors[i-1]>14);
    if(anchors.length<2) return body.map(l=>l.cells.map(c=>c.text));
    const colOf=x=>{ let k=0; anchors.forEach((a,i)=>{ if(x>=a-8) k=i; }); return k; };
    const rows=[]; let prev=null, prevY=0, prevPage=-1;
    body.forEach(l=>{ const row=new Array(anchors.length).fill("");
      l.cells.forEach(c=>{ const k=colOf(c.x); row[k]=row[k]?row[k]+" "+c.text:c.text; });
      const firstEmpty=!row[0], filled=row.filter(Boolean).length;
      // a wrapped line of the row above (description running onto a second line)
      if(prev&&firstEmpty&&filled<=2&&l.page===prevPage&&l.y-prevY<20){ row.forEach((v,i)=>{ if(v) prev[i]=prev[i]?prev[i]+" "+v:v; }); prevY=l.y; return; }
      rows.push(row); prev=filled>=2?row:null; prevY=l.y; prevPage=l.page; });
    return rows; }
  const api={pdfToRows,importRows,importWorkbook,analyzeSheet,makeProduct,classify,specs,baseModel};
  if(typeof module!=="undefined"&&module.exports) module.exports=api; else root.CatalogImport=api;
})(this);
