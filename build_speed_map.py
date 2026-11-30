#!/usr/bin/env python3
"""Clip Geofabrik roads to Mainz and build GeoJSON + interactive speed map."""
import json, sys
from collections import Counter
from pathlib import Path
ROOT=Path(__file__).resolve().parent; sys.path.insert(0,str(ROOT/'vendor'))
import shapefile
from shapely.geometry import LineString,MultiLineString,box,mapping,shape
ROADS=ROOT/'gis_osm_roads_free_1.shp'; BOUNDARY=ROOT/'mainz_boundary.geojson'
GEOJSON_OUT=ROOT/'mainz_roads_speed.geojson'; HTML_OUT=ROOT/'index.html'

def color_for(s):
    if s is None:return '#8c8c8c'
    for limit,color in [(10,'#2c7bb6'),(20,'#00a6ca'),(30,'#00ccbc'),(40,'#90eb9d'),(50,'#ffff8c'),(60,'#f9d057'),(80,'#f29e2e'),(100,'#e76818')]:
        if s<=limit:return color
    return '#d7191c'

def road_geometry(shp):
    cuts=list(shp.parts)+[len(shp.points)]
    lines=[LineString(shp.points[cuts[i]:cuts[i+1]]) for i in range(len(cuts)-1) if cuts[i+1]-cuts[i]>=2]
    return None if not lines else lines[0] if len(lines)==1 else MultiLineString(lines)

boundary_fc=json.loads(BOUNDARY.read_text(encoding='utf-8')); boundary_geometry=boundary_fc['features'][0]['geometry']; boundary=shape(boundary_geometry)
minx,miny,maxx,maxy=boundary.bounds; bbox_geom=box(minx,miny,maxx,maxy)
reader=shapefile.Reader(str(ROADS)); fields=[f[0] for f in reader.fields[1:]]; features=[]; stats=Counter()
street_classes={'motorway','motorway_link','trunk','trunk_link','primary','primary_link','secondary','secondary_link','tertiary','tertiary_link','unclassified','residential','living_street','service','road','pedestrian'}
for sr in reader.iterShapeRecords():
    sxmin,symin,sxmax,symax=sr.shape.bbox
    if sxmax<minx or sxmin>maxx or symax<miny or symin>maxy:continue
    rec=dict(zip(fields,sr.record))
    if rec.get('fclass') not in street_classes:continue
    geom=road_geometry(sr.shape)
    if geom is None or not geom.intersects(bbox_geom) or not geom.intersects(boundary):continue
    clipped=geom.intersection(boundary)
    if clipped.is_empty:continue
    if clipped.geom_type not in ('LineString','MultiLineString'):
        parts=[]
        for g in getattr(clipped,'geoms',[]):
            if g.geom_type=='LineString':parts.append(g)
            elif g.geom_type=='MultiLineString':parts.extend(g.geoms)
        if not parts:continue
        clipped=MultiLineString(parts)
    raw=rec.get('maxspeed')
    try:speed=int(raw) if raw is not None and int(raw)>0 else None
    except (TypeError,ValueError):speed=None
    stats['total']+=1; stats['with_speed' if speed is not None else 'missing']+=1
    features.append({'type':'Feature','geometry':mapping(clipped),'properties':{'osm_id':rec.get('osm_id'),'name':rec.get('name') or '未命名道路','fclass':rec.get('fclass') or '','maxspeed':speed,'color':color_for(speed)}})

collection={'type':'FeatureCollection','name':'Mainz roads clipped from Geofabrik OSM','source':'Geofabrik Rheinland-Pfalz / OpenStreetMap contributors','features':features}
GEOJSON_OUT.write_text(json.dumps(collection,ensure_ascii=False),encoding='utf-8')
roads_json=json.dumps(collection,ensure_ascii=False,separators=(',',':')); boundary_json=json.dumps(boundary_geometry,separators=(',',':'))
percent=round(100*stats['missing']/stats['total'],1) if stats['total'] else 0
html=r'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="theme-color" content="#ffffff"><title>美因茨 OSM 道路限速图</title><link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"><style>html,body,#map{height:100%;margin:0}body{font-family:system-ui,-apple-system,"Segoe UI",sans-serif}.panel{background:#fff;padding:12px 14px;border-radius:8px;box-shadow:0 1px 8px #0004;line-height:1.35;max-width:290px}.panel h1{font-size:16px;margin:0 0 6px}.panel p{font-size:12px;margin:4px 0;color:#444}.legend{cursor:pointer;user-select:none}.legend i{display:inline-block;width:22px;height:5px;margin-right:7px;vertical-align:middle}.legend div{font-size:12px;margin:4px 0}.leaflet-popup-content{font-size:14px;line-height:1.55}.leaflet-control-zoom a{width:38px!important;height:38px!important;line-height:38px!important}@media(max-width:600px){.leaflet-top.leaflet-right{max-width:calc(100vw - 72px)}.panel{padding:9px 11px}.panel h1{font-size:14px}.info-panel p:first-of-type{display:none}.legend{max-height:18px;overflow:hidden;transition:max-height .2s ease}.legend.expanded{max-height:320px}.leaflet-bottom.leaflet-right{bottom:max(4px,env(safe-area-inset-bottom))}.leaflet-control-attribution{font-size:9px}}</style></head><body><div id="map"></div><script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script><script>
const roads=__ROADS__,boundary=__BOUNDARY__;const map=L.map('map',{preferCanvas:true}).setView([49.9995,8.2736],12);L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19,attribution:'Geofabrik data · &copy; OpenStreetMap contributors'}).addTo(map);
const layer=L.geoJSON(roads,{style:f=>({color:f.properties.color,weight:3,opacity:.9}),onEachFeature:(f,l)=>{const p=f.properties;l.bindPopup(`<b>${esc(p.name)}</b><br>道路类型：${esc(p.fclass)}<br>限速：${p.maxspeed==null?'无 maxspeed 数据':p.maxspeed+' km/h'}<br><a target="_blank" href="https://www.openstreetmap.org/way/${p.osm_id}">查看 OSM</a>`);}}).addTo(map);L.geoJSON(boundary,{style:{color:'#222',weight:2,fill:false,dashArray:'6 5'},interactive:false}).addTo(map);if(layer.getBounds().isValid())map.fitBounds(layer.getBounds(),{padding:[15,15]});function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
const info=L.control({position:'topright'});info.onAdd=()=>{const d=L.DomUtil.create('div','panel info-panel');d.innerHTML='<h1>美因茨道路限速</h1><p>Geofabrik / OSM 的 maxspeed；灰色表示字段为空。</p><p><b>__TOTAL__</b> 条道路段 · <b>__MISSING__</b> 条缺失（__PERCENT__%）</p>';return d};info.addTo(map);const legend=L.control({position:'bottomright'});legend.onAdd=()=>{const d=L.DomUtil.create('div','panel legend');d.innerHTML='<b>限速图例（点击展开）</b>'+[['#2c7bb6','≤10'],['#00a6ca','11–20'],['#00ccbc','21–30'],['#90eb9d','31–40'],['#ffff8c','41–50'],['#f9d057','51–60'],['#f29e2e','61–80'],['#e76818','81–100'],['#d7191c','>100'],['#8c8c8c','无数据']].map(x=>`<div><i style="background:${x[0]}"></i>${x[1]}</div>`).join('');L.DomEvent.disableClickPropagation(d);d.addEventListener('click',()=>d.classList.toggle('expanded'));return d};legend.addTo(map);
</script></body></html>'''
html=html.replace('__ROADS__',roads_json).replace('__BOUNDARY__',boundary_json).replace('__TOTAL__',str(stats['total'])).replace('__MISSING__',str(stats['missing'])).replace('__PERCENT__',str(percent))
HTML_OUT.write_text(html,encoding='utf-8');print(f"Wrote {GEOJSON_OUT.name} and {HTML_OUT.name}: {stats['total']} roads, {stats['missing']} missing ({percent}%).")
