#!/usr/bin/env python3
"""Rebuild catalog/catalog-data.js from manufacturer price lists.
Usage: python3 tools/build-catalog.py Crestron=path/to/crestron.xlsx Extron=path/to/extron.xlsx [--date Extron="Sep 2025"]
Brands not named keep their current bundled list. Prices are never copied."""
import sys, json, os, subprocess, openpyxl, tempfile
root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
lists={}; dates={}
args=sys.argv[1:]
for a in args:
    if a.startswith("--date"): continue
    if "=" in a and a.split("=",1)[1].lower().endswith((".xlsx",".xlsm")):
        b,p=a.split("=",1); wb=openpyxl.load_workbook(p,read_only=True,data_only=True)
        lists[b]={"source":os.path.basename(p),"sheets":[{"name":ws.title,"rows":[["" if c is None else str(c) for c in r] for r in ws.iter_rows(values_only=True)]} for ws in wb.worksheets]}
    elif "=" in a: b,d=a.split("=",1); dates[b]=d
tmp=tempfile.NamedTemporaryFile("w",suffix=".json",delete=False); json.dump({"lists":lists,"dates":dates},tmp); tmp.close()
js=r"""
const fs=require('fs'),path=require('path'),root=process.argv[1],C=require(path.join(root,'catalog-import.js'));
const inp=JSON.parse(fs.readFileSync(process.argv[2])); const f=path.join(root,'catalog/catalog-data.js'); let cur={};
try{ global.window={}; eval(fs.readFileSync(f,'utf8')); cur=window.BUNDLED_CATALOG||{}; }catch(e){}
for(const [b,L] of Object.entries(inp.lists)){ const r=C.importWorkbook(L.sheets,b); if(r.error){ console.error(b+': '+r.error); process.exit(1); }
  cur[b]={date:inp.dates[b]||(cur[b]||{}).date||'',source:L.source,all:r.all,products:r.products};
  const by={}; r.products.forEach(p=>by[p.cats[0]]=(by[p.cats[0]]||0)+1); console.log(b,r.products.length,'products from',r.total,'rows',JSON.stringify(by)); }
fs.writeFileSync(f,'// Generated from manufacturer price lists by tools/build-catalog.py — prices are not included.\nwindow.BUNDLED_CATALOG='+JSON.stringify(cur)+';\n');
"""
subprocess.run(["node","-e",js,root,tmp.name],check=True)
