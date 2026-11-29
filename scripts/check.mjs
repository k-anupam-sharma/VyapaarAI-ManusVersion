import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as pages from '../public/pages.js';
import {money, escapeHtml, lineChart} from '../public/charts.js';

const data=JSON.parse(fs.readFileSync(new URL('../public/data/dashboard.demo.json',import.meta.url),'utf8'));
assert.equal(data.provenance.isDemo,true,'public fixture must be explicitly marked synthetic');
assert.equal(data.provenance.sourceLabel,'Illustrative synthetic demo data');
assert(data.customers.every(c=>!c.email&&!c.phone&&/^Sample Customer \d+$/.test(c.name)),'demo customer identities must be generic and contact-free');
assert(data.suppliers.every(s=>!s.email&&!s.phone&&!s.contact&&/^Sample Supplier \d+$/.test(s.name)),'demo supplier entries must be generic and contact-free');
const state={chartRange:'all',priceChange:10,demandChange:-5,outcomes:{},scenarios:[],chat:[],profile:{name:'Demo User',business:'My business'},language:'en-IN',readAloud:false,deviceDemo:false,tableQuery:'',tableFilter:'all',tablePage:1};
for(const page of ['home','sales','inventory','collections','pricing','growth','suppliers','advisor','merchantBox','settings','help']) {
  const html=pages[page](data,state);
  assert(html.length>100,`${page} is empty`);
  assert(!html.includes('undefined'),`${page} has an undefined value`);
  console.log(`${page}: demo render passed`);
}
for(const route of ['/sales','/inventory','/collections','/suppliers','/pricing']) {
  const html=pages.renderDataTable(data,state,route);
  assert(html.includes('<tbody>'));
  assert(!html.includes('undefined'));
}
state.tableQuery='no-match-record-000';
assert(pages.renderDataTable(data,state,'/collections').includes('No matching records'));
state.tableQuery='';state.tableFilter='promised';
assert(pages.renderDataTable(data,state,'/collections').includes('0 records'));
state.outcomes[data.receivables[0].invoice]={status:'Promise to pay',date:'2026-12-01'};
assert(pages.renderDataTable(data,state,'/collections').includes('1–1 of 1 records'));
const totals=pages.totals(data);
assert.equal(totals.revenue,data.salesSeries.reduce((s,r)=>s+r.revenue,0));
assert.equal(totals.pending,data.snapshot.pendingReceivables);
assert.equal(totals.orders,data.provenance.salesRows);
for(const [price,demand] of [[0,0],[10,0],[-20,-5],[20,-50],[30,50]]) {
  const html=pages.scenarioResults(data,{priceChange:price,demandChange:demand});
  const rev=totals.revenue*(1+price/100)*(1+demand/100);
  const profit=rev-totals.cogs*(1+demand/100);
  assert(html.includes(money(rev)));assert(html.includes(money(profit)));
  assert(!html.includes('NaN'));
}
assert.equal(escapeHtml('<script>"hi"&'), '&lt;script&gt;&quot;hi&quot;&amp;');
assert(lineChart([],[],'empty').includes('No time-series'));
const manifestPath=new URL('../public/manus-routes.json',import.meta.url);
if(fs.existsSync(manifestPath)) {
  const manifest=JSON.parse(fs.readFileSync(manifestPath,'utf8'));
  assert.deepEqual(manifest.routes.map(r=>r.path),pages.routes.map(r=>r.path));
}
assert(pages.collections(data,state).includes('data-call-agent="collections"'));
assert(pages.sales(data,state).includes('data-call-agent="ledger"'));
assert(pages.suppliers(data,state).includes('data-call-agent="supplier"'));
for(const page of ['advisor','settings']) {
  const html=pages[page](data,state);
  for(const role of ['collections','ledger','supplier'])assert(html.includes(`data-call-agent="${role}"`));
}
for(const file of ['app.js','pages.js','voice-calls.js','index.html']) {
  const source=fs.readFileSync(new URL(`../public/${file}`,import.meta.url),'utf8');
  assert(!/bn-[a-f0-9]{20,}/i.test(source),`${file} must not embed a Bolna credential`);
  assert(!/BOLNA_API_KEY|BOLNA_AGENT_ID_/.test(source),`${file} must not access protected environment values`);
}
assert(!fs.existsSync(new URL('../public/data/dashboard.json',import.meta.url)),'raw imported data must not be publishable');
assert(!fs.existsSync(new URL('../public/data/kpis.json',import.meta.url)),'raw KPI snapshot must not be publishable');
console.log('All demo, privacy and calling-entry source checks passed. Browser checks are separate.');
