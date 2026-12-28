"use strict";
const $=id=>document.getElementById(id), fmt=(v,d=0)=>Number(v).toLocaleString("en-IN",{maximumFractionDigits:d}), pct=(v,d=0)=>fmt(v,d)+"%";
const el=(tag,t,cls)=>{const n=document.createElement(tag);if(t!==undefined)n.textContent=t;if(cls)n.className=cls;return n;};
const sv=(tag,attrs={},text)=>{const n=document.createElementNS("http://www.w3.org/2000/svg",tag);Object.entries(attrs).forEach(([k,v])=>n.setAttribute(k,v));if(text!==undefined)n.textContent=text;return n;};
async function get(path){const r=await fetch(path);const j=await r.json();if(!r.ok)throw Error(j.error||"Request failed");return j}
const params=()=>new URLSearchParams({building:$("building").value,start:$("start").value,end:$("end").value});
function drawKPIs(d){const k=d.kpi;const lines=[
 ["ENERGY CONSUMED",fmt(k.total_kwh/1000,2)+" MWh",fmt(k.records)+" meter-hours"],
 ["COINCIDENT PEAK",fmt(k.coincident_peak_kw,1)+" kW",k.ts.replace("T"," ")],
 ["ILLUSTRATIVE COST","₹"+fmt(k.illustrative_cost_inr),"Fictional time-of-use tariff"],
 ["REVIEW FLAGS",fmt(k.anomalies),fmt(k.holdout_rows)+" eligible held-out meter-hours"]
 ];$("kpis").replaceChildren(...lines.map(([a,b,c])=>{const n=el("article",undefined,"kpi");n.append(el("small",a),el("strong",b),el("span",c));return n;}))}
function trend(rows){const chart=$("trend");chart.replaceChildren();const L=54,R=704,T=18,B=247;const max=Math.max(1,...rows.flatMap(r=>[r.kwh,r.baseline_kwh]))*1.08;const x=i=>rows.length===1?(L+R)/2:L+i*(R-L)/(rows.length-1),y=v=>B-v/max*(B-T);
 for(let i=0;i<=4;i++){let val=max*i/4;chart.append(sv("line",{x1:L,x2:R,y1:y(val),y2:y(val),class:"gridline"}),sv("text",{x:L-8,y:y(val)+3,"text-anchor":"end",class:"axis"},fmt(val)))}
 const path=key=>rows.map((r,i)=>(i?"L":"M")+x(i).toFixed(2)+" "+y(r[key]).toFixed(2)).join(" ");
 chart.append(sv("path",{d:path("baseline_kwh"),class:"baselineline"}),sv("path",{d:path("kwh"),class:"trendline"}));
 rows.forEach((r,i)=>{if(r.flags||rows.length===1){const circ=sv("circle",{cx:x(i),cy:y(r.kwh),r:3.8,class:"dot"});circ.append(sv("title",{},r.day+": "+fmt(r.kwh,2)+" kWh; "+r.flags+" flags"));chart.append(circ)}});
 const indices=[...new Set([0,Math.floor((rows.length-1)/3),Math.floor((rows.length-1)*2/3),rows.length-1])];indices.forEach(i=>chart.append(sv("text",{x:x(i),y:B+19,"text-anchor":i===0?"start":i===rows.length-1?"end":"middle",class:"axis"},rows[i].day.slice(5))));
 chart.append(sv("text",{x:4,y:10,class:"axis"},"kWh"));
}
function heat(rows){const svg=$("heat");svg.replaceChildren();const map=new Map(rows.map(r=>[r.weekday+"-"+r.hour,r.mean_meter_kwh]));const maximum=Math.max(1,...rows.map(r=>r.mean_meter_kwh));const days=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];const w=25.4,h=25.8,L=67,T=20;
 for(let d=0;d<7;d++){svg.append(sv("text",{x:11,y:T+d*h+16,class:"heatlabel"},days[d]));for(let hr=0;hr<24;hr++){const val=map.get(d+"-"+hr);const alpha=val===undefined?0:.12+Math.pow(val/maximum,.78)*.88;const node=sv("rect",{x:L+hr*w,y:T+d*h,width:w-2,height:h-2,rx:1,fill:val===undefined?"#314138":"#b0e978","fill-opacity":val===undefined?1:alpha});node.append(sv("title",{},days[d]+" "+String(hr).padStart(2,"0")+":00 — "+(val===undefined?"Not observed":fmt(val,2)+" kWh")));svg.append(node)}}
 for(let hr=0;hr<24;hr+=3)svg.append(sv("text",{x:L+hr*w+3,y:T+7*h+15,class:"heatlabel"},String(hr).padStart(2,"0")));
 svg.append(sv("text",{x:11,y:235,class:"heatlabel"},"Hour"),sv("text",{x:670,y:235,class:"heatlabel","text-anchor":"end"},"Max "+fmt(maximum,1)+" kWh"));
}
function tou(d){const box=$("tou");box.replaceChildren();d.time_of_use.forEach(r=>{const n=el("div",undefined,"barrow"),head=el("div",undefined,"bar-head"),p=el("progress");head.append(el("span",r.window),el("b",fmt(r.kwh/1000,2)+" MWh"));p.max=100;p.value=r.kwh/d.kpi.total_kwh*100;p.setAttribute("aria-label",r.window+" energy share");n.append(head,p,el("small","₹"+fmt(r.tariff_inr,1)+"/kWh · ₹"+fmt(r.illustrative_cost_inr)));box.append(n)});$("callout").textContent=pct(d.kpi.peak_tariff_pct,1)+" of energy falls in the 17:00–22:00 peak tariff window; examine scheduling before planning any change. Night consumption (22:00–06:00): "+pct(d.kpi.night_pct,1)+".";
}
function table(id,rows,fn){const body=$(id);body.replaceChildren();if(!rows.length){const tr=el("tr"),td=el("td","No flagged intervals in this range.");td.colSpan=7;tr.append(td);body.append(tr);return}rows.forEach(r=>{const tr=el("tr");fn(r).forEach(v=>tr.append(el("td",v)));body.append(tr)})}
function tables(d){table("buildings",d.buildings,r=>[r.name,fmt(r.kwh/1000,2)+" MWh",fmt(r.peak_kw,2)+" kW",fmt(r.intensity_kwh_m2,2)+" kWh/m²",pct(r.night_pct,1),r.flags]);table("flags",d.anomalies,r=>[r.ts.replace("T"," "),r.building_id,fmt(r.kwh,2),fmt(r.expected_kwh,2),fmt(r.deviation_kwh,2),fmt(r.robust_z,2),r.label])}
function evalPanel(info){const e=info.evaluation;const data=[["Precision",pct(e.precision*100,1)],["Recall",pct(e.recall*100,1)],["True positive",e.tp],["False positive",e.fp]];$("evaluation").replaceChildren(...data.map(([a,b])=>{const box=el("div");box.append(el("b",b),el("small",a));return box;}));$("quality").textContent=fmt(info.metadata.quality.rows)+" rows • "+pct(info.metadata.quality.coverage_pct,1)+" expected-hour coverage • "+fmt(e.test_rows)+" holdout rows; "+e.fn+" missed injected flags.";
}
async function refresh(){try{$("error").textContent="";const d=await get("/api/dashboard?"+params());drawKPIs(d);trend(d.trend);heat(d.heatmap);tou(d);tables(d);}catch(e){$("error").textContent=e.message;}}
$("apply").addEventListener("click",refresh);$("export").addEventListener("click",()=>{location.href="/api/export?"+params()});
async function init(){try{const info=await get("/api/info");for(const b of info.buildings){const o=el("option",b.name);o.value=b.building_id;$("building").append(o)}for(const id of ["start","end"]){$(id).min=info.metadata.start;$(id).max=info.metadata.end} $("start").value=info.metadata.start;$("end").value=info.metadata.end;evalPanel(info);await refresh()}catch(e){$("error").textContent=e.message}}
init();
