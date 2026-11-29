import {initCallControls, openAgentCall} from './voice-calls.js';
import {icon, hydrateIcons} from './icons.js';
import {escapeHtml as e, money, number, pct, dateLabel} from './charts.js';
import {routes,home,sales,inventory,collections,pricing,growth,suppliers,advisor,merchantBox,settings,help,renderDataTable,scenarioResults,savedScenarios,totals,salesConfigs,purchaseConfigs} from './pages.js';

const $ = id => document.getElementById(id);
function stored(key,fallback) { try { return JSON.parse(localStorage.getItem(`vyapaar-${key}`)) ?? fallback; } catch { return fallback; } }
function save(key,value) { try { localStorage.setItem(`vyapaar-${key}`,JSON.stringify(value)); } catch { toast('This browser could not save local preferences.'); } }
const state={path:location.pathname.replace(/\/$/,'')||'/',tableQuery:'',tableFilter:'all',tablePage:1,chartRange:'all',priceChange:10,demandChange:-5,chat:[],profile:stored('profile',{name:'Demo User',business:'My business'}),outcomes:stored('outcomes',{}),scenarios:stored('scenarios',[]),language:stored('language','en-IN'),readAloud:stored('read-aloud',false),deviceDemo:stored('device-demo',false)};
if(!state.profile || typeof state.profile.name!=='string' || typeof state.profile.business!=='string') state.profile={name:'Demo User',business:'My business'};
if(!Array.isArray(state.scenarios))state.scenarios=[];
state.scenarios=state.scenarios.filter(s=>s && typeof s.priceChange==='number' && typeof s.demandChange==='number' && Number.isFinite(s.priceChange) && Number.isFinite(s.demandChange) && Math.abs(s.priceChange)<=30 && Math.abs(s.demandChange)<=50 && typeof s.date==='string');
if(!state.outcomes || typeof state.outcomes!=='object' || Array.isArray(state.outcomes))state.outcomes={};
let data=null,toastTimer,recognition=null;
const isDemo=()=>data?.provenance?.isDemo===true;

function toast(text) {
  $('toast').textContent=text;$('toast').classList.add('show');
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.remove('show'),3500);
}
function setProfile() {
  $('greeting').innerHTML=`Welcome back, ${e(state.profile.name.split(' ')[0])} <span class="greeting-spark">✦</span>`;
  document.querySelector('.workspace-card strong').textContent=state.profile.business;
  document.querySelector('.avatar-button').textContent=state.profile.name.split(' ').filter(Boolean).slice(0,2).map(n=>n[0]).join('').toUpperCase()||'DU';
}
function closeMobile() {$('sidebar').classList.remove('open');$('mobileShade').classList.remove('show');}
function navigate(path,options={}) {
  if(!routes.some(r=>r.path===path))path='/';
  if(options.push!==false && location.pathname!==path)history.pushState({},'',path);
  state.path=path;state.tablePage=1;state.tableQuery=options.query||'';state.tableFilter='all';
  if(recognition){recognition.abort();recognition=null;}
  closeMobile();$('searchDialog').close();$('modal').close();
  render();window.scrollTo({top:0,behavior:'instant'});
}
function render() {
  if(!data)return;
  const page=routes.find(r=>r.path===state.path);
  document.title=`${page?.title||'Dashboard'} | Vyapaar AI`;
  const renderers={'/':home,'/sales':sales,'/inventory':inventory,'/collections':collections,'/pricing':pricing,'/growth':growth,'/suppliers':suppliers,'/advisor':advisor,'/merchant-box':merchantBox,'/settings':settings,'/help':help};
  $('app').innerHTML=(renderers[state.path]||home)(data,state);
  document.querySelectorAll('.nav-link').forEach(el=>{const active=el.dataset.route===state.path;el.classList.toggle('active',active);if(active)el.setAttribute('aria-current','page');else el.removeAttribute('aria-current');});
  if($('dataTable')){updateTable();if($('tableSearch'))$('tableSearch').value=state.tableQuery;}
  if(state.path==='/growth')updateSimulator();
  if(state.path==='/advisor')renderChat();
  setProfile();
}
function updateTable(){if($('dataTable'))$('dataTable').innerHTML=renderDataTable(data,state,state.path);}
function updateSimulator() {
  $('simResults').innerHTML=scenarioResults(data,state);
  $('pricePercent').textContent=`${state.priceChange>=0?'+':''}${state.priceChange}%`;
  $('demandPercent').textContent=`${state.demandChange>=0?'+':''}${state.demandChange}%`;
  $('priceChange').value=state.priceChange;$('demandChange').value=state.demandChange;
  document.querySelectorAll('[data-price]').forEach(b=>b.classList.toggle('active',Number(b.dataset.price)===state.priceChange));
  $('savedScenarios').innerHTML=savedScenarios(state);
}
function showModal(title,body,actions='') {
  $('modalContent').innerHTML=`<div class="modal-body"><div class="modal-header"><h2>${title}</h2><button class="icon-button" data-action="close-modal" aria-label="Close dialog">${icon('close')}</button></div>${body}${actions?`<div class="modal-actions">${actions}</div>`:''}</div>`;
  if(!$('modal').open)$('modal').showModal();
}
function sourceDetails() {
  if(isDemo()) {
    const t=totals(data);
    showModal('About the public demo data',`<p>This public preview uses an illustrative synthetic dataset. Names, amounts, product history, dates and operational scores are fictional examples, not real company records or performance.</p><div class="modal-details"><div><span>Demo sales period</span><strong>${dateLabel(data.provenance.salesStart)} – ${dateLabel(data.provenance.salesEnd)}</strong></div><div><span>Illustrative revenue</span><strong>${money(t.revenue,false)}</strong></div><div><span>Illustrative sale lines</span><strong>${number(t.orders)}</strong></div><div><span>Sample customer entries</span><strong>${number(data.customers.length)}</strong></div><div><span>Sample supplier entries</span><strong>${number(data.suppliers.length)}</strong></div><div><span>Sample receivables</span><strong>${number(data.receivables.length)}</strong></div></div><p style="margin-top:17px">No private customer or supplier contacts, source business exports or current market data are included. Analytics are fictional examples; the owner-only Bolna calling feature is separate from these demo records.</p>`, `<button class="btn-primary" data-action="close-modal">Understood ${icon('check')}</button>`);
    return;
  }
  const t=totals(data),s=data.snapshot;
  showModal('A note on your data',`<p>Your files are imported records, not a live connection. The supplied snapshot and raw sales CSV report different revenue totals, so the main dashboard uses the actual CSV totals consistently.</p><div class="modal-details"><div><span>Sales CSV revenue</span><strong>${money(t.revenue,false)}</strong></div><div><span>Supplied KPI snapshot revenue</span><strong>${money(s.totalRevenue,false)}</strong></div><div><span>CSV gross profit</span><strong>${money(t.grossProfit,false)}</strong></div><div><span>CSV reporting period</span><strong>${dateLabel(data.provenance.salesStart)} – ${dateLabel(data.provenance.salesEnd)}</strong></div><div><span>Receivable records</span><strong>2026 invoice dates</strong></div><div><span>Collection rate</span><strong>Supplied snapshot: ${pct(s.collectionRate)}</strong></div></div><p style="margin-top:17px">Gross profit = recorded sales revenue minus estimated COGS using each SKU’s StandardMarkup. These are sale-line records, not verified unique customer orders. Pricing history, POs and receivables have their own source periods; overdue days are supplied values.</p>`, `<button class="btn-primary" data-action="close-modal">Understood ${icon('check')}</button>`);
}
function notifications() {
  const t=totals(data),risk=data.suppliers.filter(s=>s.reliability<5).length;
  const context=isDemo()?'in the illustrative demo dataset':'in source records';
  showModal(isDemo()?'A few demo examples':'A few things to keep an eye on',`<div class="alert-list"><div class="alert-row"><span>${icon('wallet')}</span><div><strong>${number(t.overdueCount)} invoices need follow-up</strong><p>${money(t.overdueAmount)} overdue ${context}.</p></div><a href="/collections" data-route="/collections" class="text-link">${icon('arrow-right')}</a></div><div class="alert-row"><span>${icon('box')}</span><div><strong>${t.lowStock} SKUs are below reorder point</strong><p>Review before your next stock purchase.</p></div><a href="/inventory" data-route="/inventory" class="text-link">${icon('arrow-right')}</a></div><div class="alert-row"><span>${icon('truck')}</span><div><strong>${risk} suppliers may need a closer look</strong><p>Reliability scores are illustrative examples.</p></div><a href="/suppliers" data-route="/suppliers" class="text-link">${icon('arrow-right')}</a></div></div><p style="margin-top:18px">${isDemo()?'Fictional sample metrics only; no live alerts are generated.':'These are insights from imported files, not real-time notifications.'}</p>`);
}
function followup(invoice) {
  const r=data.receivables.find(x=>x.invoice===invoice);if(!r)return;
  const out=state.outcomes[invoice]||{};
  showModal('A thoughtful payment follow-up',`<p>Review ${e(r.name)}’s invoice and save a demo outcome. Nothing is sent or updated in your source files.</p><div class="modal-details"><div><span>Invoice</span><strong>${e(r.invoice)}</strong></div><div><span>Amount pending</span><strong>${money(r.amount,false)}</strong></div><div><span>Contact information</span><strong>${e(r.phone||'Not provided')}</strong></div><div><span>Due date</span><strong>${dateLabel(r.dueDate)}</strong></div></div><div class="field"><label for="followupDraft">Suggested follow-up draft (not sent)</label><textarea id="followupDraft" readonly>Hello ${e(r.name)}, this is a friendly reminder about invoice ${e(r.invoice)} for ${money(r.amount,false)}. Could you please let us know a convenient payment date? Thank you.</textarea></div><form id="outcomeForm" data-invoice="${e(invoice)}"><div class="form-grid" style="margin-top:17px"><div class="field"><label for="outcomeStatus">Record demo outcome</label><select id="outcomeStatus">${['Follow-up drafted','Promise to pay','Callback requested','Disputed','Payment claimed (unverified)'].map(x=>`<option ${out.status===x?'selected':''}>${x}</option>`).join('')}</select></div><div class="field"><label for="promiseDate">Commitment / callback date</label><input type="date" id="promiseDate" value="${e(out.date||'')}"></div></div><div class="field"><label for="outcomeNotes">Notes</label><textarea id="outcomeNotes" maxlength="300" placeholder="Add context for your next follow-up…">${e(out.notes||'')}</textarea></div><div class="modal-actions"><button type="button" class="btn-secondary" data-action="collection-info">Bolna setup</button><button type="submit" class="btn-primary">${icon('check')}Save demo outcome</button></div></form>`);
}
function supplierDetails(id) {
  const s=data.suppliers.find(x=>x.id===id);if(!s)return;
  const intro=isDemo()?'This is a fictional sample supplier record; the public demo contains no contact details.':'Supplier information as provided in your imported source. Confirm contact details before external outreach.';
  showModal(e(s.name),`<p>${intro}</p><div class="modal-details">${[['Supplier ID',s.id],['Contact person',s.contact],['Category',s.category],['Email',s.email],['Phone',s.phone],['Reliability',`${s.reliability} / 10`],['Purchase spend',money(s.spend,false)],['Purchase orders',s.orders]].map(([k,v])=>`<div><span>${k}</span><strong>${e(v||'Not provided')}</strong></div>`).join('')}</div><p style="margin-top:18px">${s.reliability<5?'This example reliability score suggests a review.':'Keep an eye on the relationship as your purchasing needs grow.'} No supplier calls or purchase orders are initiated.</p>`, `<button class="btn-primary" data-action="close-modal">Back to suppliers ${icon('check')}</button>`);
}
function priceDetails(id) {
  const p=data.priceHistory.find(x=>x.id===id);if(!p)return;
  showModal('A closer look at this price change',`<p><strong>${e(p.name)}</strong><br>${e(p.productId)} · ${dateLabel(p.date)}</p><div class="modal-details">${[['Recorded price change',`${money(p.oldPrice,false)} → ${money(p.newPrice,false)}`],['Change in price',`${p.changePercent}%`],['Recorded volume impact',`${p.volumeImpactPercent}%`],['Reported margin change',`${p.marginChangePercent}%`]].map(([k,v])=>`<div><span>${k}</span><strong>${e(v)}</strong></div>`).join('')}</div><p style="margin-top:18px">${e(p.notes)}</p><p style="margin-top:10px">Historical context only. This is not a current competitor comparison or guaranteed future result.</p>`, `<a href="/growth" data-route="/growth" class="btn-primary">Explore a scenario ${icon('arrow-right')}</a>`);
}
const setupInfo={
  'Databricks Genie':{fields:['Databricks workspace host','Genie space ID','Service-principal OAuth or PAT (server-only)','Query adapter, authorization and timeout handling'],text:'Use Genie to query your own business data. Connect it through an authenticated backend and reconcile reporting periods before combining analytics.'},
  'Anakin':{fields:['Anakin project / workflow identifier','API credentials (server-only)','Approved competitor URLs and product mappings','Source URL, timestamp, currency and price normalization'],text:'The Price Advisor needs source-linked research results from a configured Anakin workflow. No scraping or competitor-price lookup runs in this preview.'},
  'Bolna AI':{fields:['Bolna API key (server-only)','Collections agent ID and outbound telephony setup','Verified customer phone mapping and consent policy','Authenticated outcome webhook and durable call records'],text:'Enable approved customer follow-up calling through a secured backend. Review recipients, business context and calling rules before any outbound call.'},
  'ElevenLabs':{fields:['ElevenLabs API key (server-only)','Chosen voice ID / conversational agent configuration','Streaming audio adapter and input microphone permissions','Locale support and session limits'],text:'Give the AI Advisor its intended conversational voice. The browser voice demonstration here is separate from ElevenLabs and does not use provider credentials.'}
};
function integrationSetup(name) {
  if(name==='Bolna AI'){ $('modal').close();openAgentCall('collections');return; }
  const info=setupInfo[name];if(!info)return;
  showModal(`${e(name)} · connection requirements`,`<p>${info.text}</p><div class="timeline">${info.fields.map((x,i)=>`<div class="timeline-item"><strong>${i+1}. ${e(x)}</strong></div>`).join('')}</div><p>No connection has been established. Store provider secrets in a protected backend environment, never in this static browser app.</p>`, `<a href="/settings" data-route="/settings" class="btn-primary">Integration overview ${icon('arrow-right')}</a>`);
}
function research() {
  showModal('Your next pricing question',`<p>Choose a product to prepare a research brief. Live competitor lookup needs the Anakin integration; no prices will be invented.</p><form id="researchForm"><div class="field"><label for="researchProduct">Product to research</label><select id="researchProduct">${data.inventory.map(p=>`<option value="${e(p.id)}">${e(p.name)} · ${e(p.id)}</option>`).join('')}</select></div><div class="field"><label for="researchMarket">Market or competitors (optional)</label><input id="researchMarket" maxlength="100" placeholder="e.g. Bengaluru retail stores"></div><div class="modal-actions"><button type="submit" class="btn-primary">Prepare research brief ${icon('arrow-right')}</button></div></form>`);
}
function csvDownload(kind) {
  const t=totals(data),demo=isDemo(),source=demo?'Synthetic demo example':(data.provenance.sourceLabel||'Imported data');let rows=[];
  const period=`${dateLabel(data.provenance.salesStart)}–${dateLabel(data.provenance.salesEnd)}`;
  if(kind==='overview')rows=[['Metric','Value','Source'],['Revenue',t.revenue,source],['Gross profit',t.grossProfit,demo?'Illustrative modeled demo value':'Sales revenue less estimated COGS'],['Gross margin (%)',t.grossMargin,source],['Sale-line records',t.orders,source],['Customers',data.customers.length,source],['Pending receivables',t.pending,source],['Collection rate (%)',data.snapshot.collectionRate,source],['Sales period',period,source]];
  else if(kind==='sales')rows=[['Week','Sales revenue INR','Gross profit INR','Sale records'],...data.salesSeries.map(r=>[r.label,r.revenue,r.grossProfit,r.orders])];
  else if(kind==='inventory')rows=[['SKU','Product','Category','Quantity in stock','Reorder point','Default selling price INR'],...data.inventory.map(r=>[r.id,r.name,r.category,r.stock,r.reorder,r.price])];
  else if(kind==='suppliers')rows=[['ID','Supplier','Category','Illustrative reliability out of 10','Purchase spend INR','PO count'],...data.suppliers.map(r=>[r.id,r.name,r.category,r.reliability,r.spend,r.orders])];
  else if(kind==='collections')rows=[['Invoice','Customer','Pending INR','Due date','Illustrative overdue days','Local demo outcome','Local commitment date'],...data.receivables.map(r=>[r.invoice,r.name,r.amount,r.dueDate,r.daysOverdue,state.outcomes[r.invoice]?.status||'Not recorded',state.outcomes[r.invoice]?.date||''])];
  const cell=value=>{let text=String(value??'');if(typeof value!=='number' && /^[=+@-]/.test(text))text=`'${text}`;return `"${text.replace(/"/g,'""')}"`;};
  const blob=new Blob(['\uFEFF'+rows.map(row=>row.map(cell).join(',')).join('\r\n')],{type:'text/csv;charset=utf-8;'});
  const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=`vyapaar-${kind}-${demo?'demo':'imported'}-report.csv`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast(demo?'Fictional demo report exported.':'Your report has been exported with source labels.');
}
function openSearch() {if(!data){toast('Your business data is still loading.');return;}$('searchDialog').showModal();$('globalSearch').value='';renderSearch('');setTimeout(()=>$('globalSearch').focus(),50);}
function renderSearch(query) {
  const q=query.toLowerCase().trim();
  let results=routes.filter(r=>r.title.toLowerCase().includes(q)).map(r=>({title:r.title,subtitle:'Workspace page',route:r.path,icon:r.icon}));
  if(q.length>=2) {
    results=results.concat(data.inventory.filter(r=>`${r.name} ${r.id} ${r.category}`.toLowerCase().includes(q)).slice(0,5).map(r=>({title:r.name,subtitle:`${r.id} · ${r.stock} in stock`,route:'/inventory',query:r.id,icon:'box'})),data.suppliers.filter(r=>`${r.name} ${r.category}`.toLowerCase().includes(q)).slice(0,4).map(r=>({title:r.name,subtitle:'Supplier record',route:'/suppliers',query:r.name,icon:'truck'})),data.receivables.filter(r=>`${r.name} ${r.invoice}`.toLowerCase().includes(q)).slice(0,4).map(r=>({title:r.name,subtitle:`${r.invoice} · ${money(r.amount)} pending`,route:'/collections',query:r.invoice,icon:'wallet'})));
  }
  $('searchResults').innerHTML=results.length?results.slice(0,15).map(r=>`<a class="search-result" href="${r.route}" data-route="${r.route}" data-query="${e(r.query||'')}">${icon(r.icon)}<div>${e(r.title)}<small>${e(r.subtitle)}</small></div>${icon('arrow-up-right')}</a>`).join(''):'<div class="empty-message">No matching records. Try a product, supplier or workspace name.</div>';
}
function renderChat() {
  if(!state.chat.length)return;
  $('chatMessages').innerHTML=state.chat.map(m=>`<div class="chat-message ${m.role==='user'?'user':''}">${e(m.text)}${m.route?`<br><a href="${m.route}" data-route="${m.route}" class="message-route">${e(m.routeTitle||'Open agent')} ${icon('arrow-right')}</a>`:''}</div>`).join('');
  $('chatMessages').scrollTop=$('chatMessages').scrollHeight;
}
function getAnswer(question) {
  const q=question.toLowerCase(),t=totals(data),demo=isDemo();
  const priceMatch=q.match(/([+-]?\d+)\s*%/);
  if(/what if|simulat|increase|raise|decrease|बढ़|कीमत|वाढ|விலை/.test(q)) {
    let price=priceMatch?Number(priceMatch[1]):10;if(/decrease|reduce|lower|कम/.test(q))price=-Math.abs(price);
    state.priceChange=Math.max(-30,Math.min(30,price));
    return {text:`Let’s explore that with the Growth Simulator. I’ve set the proposed price change to ${state.priceChange>0?'+':''}${state.priceChange}%.\n\n${demo?'The baseline is an illustrative synthetic sample, not real business performance.':'Your actual CSV baseline is '+money(t.revenue)+' revenue and '+money(t.grossProfit)+' gross profit.'} Demand is currently assumed to change by ${state.demandChange}%; you can change that assumption before comparing results. This is an estimate, not a prediction.`,route:'/growth',routeTitle:'Explore this scenario'};
  }
  if(/supplier|vendor|सप्लायर|आपूर्त|पुरवठा/.test(q)) {
    const risk=data.suppliers.filter(s=>s.reliability<5),best=[...data.suppliers].sort((a,b)=>b.reliability-a.reliability)[0];
    return {text:`${demo?'The illustrative sample':'Your imported supplier network'} has ${data.suppliers.length} entries and ${money(t.purchaseSpend)} ${demo?'fictional example':'recorded'} purchase spend.\n\n${risk.length} example suppliers have a reliability score below 5 / 10. ${best.name} is among the highest rated at ${best.reliability} / 10. ${demo?'These names, ratings and values are synthetic examples with no contact details.':'Supplier Intelligence can help you review the records.'} No vendor call or purchase is initiated.`,route:'/suppliers',routeTitle:'Review supplier intelligence'};
  }
  if(/payment|paid|pay|collect|overdue|follow.up|invoice|भुगतान|पैसे|उधार|பணம்|बकाया/.test(q)) {
    const r=data.receivables[0];
    return {text:`There is ${money(t.pending)} pending across ${data.receivables.length} ${demo?'fictional sample':'supplied'} invoices. ${t.overdueCount} are marked overdue ${demo?'in the example data':'in the source file'}, totaling ${money(t.overdueAmount)}.\n\nA sample starting point is ${r.name}: ${money(r.amount)} pending, ${r.daysOverdue} example overdue days. The Collections Agent lets you prepare a follow-up and record a local demo outcome. To talk with Meera by phone, open Collections and use Call Meera. The real calling feature requires owner sign-in, an entered phone number and explicit consent; these sample invoices never trigger automatic calls.`,route:'/collections',routeTitle:'Review collection follow-ups'};
  }
  if(/inventory|stock|reorder|product|स्टॉक|सामान|माल/.test(q))return {text:`The ${demo?'fictional demo':'business'} catalog contains ${data.inventory.length} SKUs. ${t.lowStock} are below the example reorder threshold, including ${t.outOfStock} with no stock.\n\n${demo?'All product names, quantities and thresholds are synthetic examples, not live inventory.':'These are imported inventory quantities, not a live feed.'} Review each threshold before preparing new purchase orders.`,route:'/inventory',routeTitle:'Check your inventory'};
  if(/price|pricing|competitor|market|दाम/.test(q))return {text:`The Price Advisor can help you review ${data.priceHistory.length} ${demo?'synthetic historical example':'supplied historical'} price records and prepare a product research brief.\n\nLive competitor research requires Anakin, which is not connected. I won’t invent competitor prices. You can inspect the illustrative volume/margin examples, then use the Growth Simulator to explore a new price.`,route:'/pricing',routeTitle:'Open the Price Advisor'};
  if(/hello|hi\b|namaste|नमस्ते|வணக்கம்|नमस्कार/.test(q))return {text:`Hello ${state.profile.name.split(' ')[0]}! I’m your ${demo?'synthetic-data demo':'data-grounded'} preview advisor. I can help you explore sales, collections, suppliers, inventory or a price scenario.\n\nI use ${demo?'fictional sample values':'imported files'} and topic routing, not a live language model or Genie connection. What would you like to understand?`};
  if(demo)return {text:`This public preview is powered by an illustrative synthetic dataset. It shows ${number(t.orders)} fictional sale-line records and ${money(t.revenue)} in sample revenue; gross profit is a modeled ${money(t.grossProfit)} (${pct(t.grossMargin)} margin).\n\nThe customer and supplier names, sales, receivables, inventory, pricing history and performance metrics are all examples, not real business records. Bolna phone conversations are available separately for the authorized owner; the analytics and this text advisor remain demos. Ask me to explore sales, pricing, growth, suppliers, inventory or collections.`,route:'/sales',routeTitle:'See the demo analytics'};
  return {text:`Here’s the bigger picture: your sales CSV contains ${number(t.orders)} sale-line records and ${money(t.revenue)} revenue. Markup-based gross profit is ${money(t.grossProfit)} (${pct(t.grossMargin)} margin).\n\nI’m a rule-based preview assistant. I can route you to sales, pricing, growth, suppliers, inventory or collections — try asking about one of those topics.`,route:'/sales',routeTitle:'See the sales analytics'};
}
function sendQuestion(question) {
  const text=String(question||'').trim().slice(0,500);if(!text)return;
  if(state.path!=='/advisor')navigate('/advisor');
  const answer=getAnswer(text);
  state.chat.push({role:'user',text},{role:'assistant',...answer});
  if(state.chat.length>40)state.chat=state.chat.slice(-40);
  renderChat();if($('chatInput'))$('chatInput').value='';
  if(state.readAloud)speak(answer.text);
}
function speak(text) {
  if(!('speechSynthesis' in window)){toast('Speech playback is unavailable in this browser.');return;}
  window.speechSynthesis.cancel();
  const utterance=new SpeechSynthesisUtterance(text);utterance.lang=state.language;utterance.rate=.95;
  const voices=window.speechSynthesis.getVoices(),voice=voices.find(v=>v.lang.toLowerCase()===state.language.toLowerCase())||voices.find(v=>v.lang.toLowerCase().startsWith(state.language.split('-')[0]));
  if(voice)utterance.voice=voice;
  window.speechSynthesis.speak(utterance);
}
function startVoice() {
  const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
  if(!Speech){showModal('A voice experience, when supported',`<p>This browser does not support speech recognition. Use the text conversation or a sample question instead. Browser microphone permissions and regional voice support vary; this is not an ElevenLabs or Bolna connection.</p>`,`<a href="/advisor" data-route="/advisor" class="btn-primary">Use the text advisor ${icon('arrow-right')}</a>`);return;}
  if(recognition){recognition.abort();recognition=null;return;}
  const current=new Speech();recognition=current;current.lang=state.language;current.interimResults=false;current.maxAlternatives=1;
  current.onstart=()=>toast('Listening… speak a short business question.');
  current.onresult=event=>{const text=event.results?.[0]?.[0]?.transcript;recognition=null;if(text)sendQuestion(text);else toast('No speech captured. Please try again.');};
  current.onerror=event=>{recognition=null;toast(event.error==='not-allowed'?'Microphone permission was denied. You can still type a question.':`Voice capture unavailable (${event.error}). Try a typed question.`);};
  current.onend=()=>{recognition=null;};
  try{current.start();}catch{recognition=null;toast('Could not start voice capture. Please type your question.');}
}
function bindEvents() {
  document.addEventListener('click',event=>{
    const target=event.target.closest('a,button');if(!target)return;
    if(target.dataset.route){event.preventDefault();navigate(target.dataset.route,{query:target.dataset.query||''});return;}
    if(!data)return;
    if(target.dataset.export){csvDownload(target.dataset.export);return;}
    if(target.dataset.filter){state.tableFilter=target.dataset.filter;state.tablePage=1;document.querySelectorAll('[data-filter]').forEach(b=>b.classList.toggle('active',b===target));updateTable();return;}
    if(target.dataset.page){state.tablePage=Math.max(1,Number(target.dataset.page));updateTable();return;}
    if(target.hasAttribute('data-price')){state.priceChange=Number(target.dataset.price);updateSimulator();return;}
    if(target.hasAttribute('data-load-scenario')){const s=state.scenarios[Number(target.dataset.loadScenario)];if(s){state.priceChange=s.priceChange;state.demandChange=s.demandChange;updateSimulator();toast('Saved scenario loaded.');}return;}
    if(target.dataset.followup){followup(target.dataset.followup);return;}
    if(target.dataset.supplier){supplierDetails(target.dataset.supplier);return;}
    if(target.dataset.priceDetail){priceDetails(target.dataset.priceDetail);return;}
    if(target.dataset.integration){integrationSetup(target.dataset.integration);return;}
    if(target.dataset.question){sendQuestion(target.dataset.question);return;}
    switch(target.dataset.action) {
      case 'close-modal':$('modal').close();break;
      case 'provenance':sourceDetails();break;
      case 'collection-info':integrationSetup('Bolna AI');break;
      case 'research':research();break;
      case 'reset-scenario':state.priceChange=0;state.demandChange=0;updateSimulator();break;
      case 'save-scenario':state.scenarios.push({priceChange:state.priceChange,demandChange:state.demandChange,date:new Date().toISOString()});save('scenarios',state.scenarios);updateSimulator();toast('Scenario saved in this browser.');break;
      case 'clear-scenarios':if(!state.scenarios.length){toast('No saved scenarios to clear.');break;}showModal('Clear saved scenarios?',`<p>Remove ${state.scenarios.length} saved what-if scenarios from this browser? This does not change your business source files.</p>`,`<button class="btn-secondary" data-action="close-modal">Keep them</button><button class="btn-primary" data-action="confirm-clear-scenarios">Clear scenarios</button>`);break;
      case 'confirm-clear-scenarios':state.scenarios=[];save('scenarios',[]);$('modal').close();updateSimulator();toast('Local saved scenarios cleared.');break;
      case 'advisor-voice':case 'box-voice':startVoice();break;
      case 'device-demo':state.deviceDemo=!state.deviceDemo;save('device-demo',state.deviceDemo);render();toast(state.deviceDemo?'Simulated device session started. No hardware is connected.':'Simulated device session ended.');break;
    }
  });
  document.addEventListener('input',event=>{
    const el=event.target;
    if(el.id==='tableSearch'){state.tableQuery=el.value;state.tablePage=1;updateTable();}
    if(el.id==='globalSearch')renderSearch(el.value);
    if(el.id==='priceChange'){state.priceChange=Number(el.value);updateSimulator();}
    if(el.id==='demandChange'){state.demandChange=Number(el.value);updateSimulator();}
  });
  document.addEventListener('change',event=>{
    const el=event.target;
    if(el.id==='chartRange'){state.chartRange=el.value;render();}
    if(el.id==='advisorLanguage'||el.id==='boxLanguage'){state.language=el.value;save('language',state.language);toast('Browser voice language preference saved.');}
    if(el.id==='readAloud'){state.readAloud=el.checked;save('read-aloud',state.readAloud);if(!state.readAloud && 'speechSynthesis' in window)window.speechSynthesis.cancel();}
    if(el.id==='outcomeStatus')$('promiseDate').required=el.value==='Promise to pay';
  });
  document.addEventListener('submit',event=>{
    const form=event.target;
    if(form.id==='chatForm'){event.preventDefault();sendQuestion($('chatInput').value);}
    if(form.id==='profileForm'){event.preventDefault();const name=$('profileName').value.trim(),business=$('businessName').value.trim();if(!name||!business){toast('Please add a name and business name.');return;}state.profile={name,business};save('profile',state.profile);setProfile();toast('Your local workspace preferences are saved.');}
    if(form.id==='outcomeForm'){
      event.preventDefault();const status=$('outcomeStatus').value,date=$('promiseDate').value;
      if(status==='Promise to pay' && !date){toast('Please choose a promised payment date.');$('promiseDate').focus();return;}
      state.outcomes[form.dataset.invoice]={status,date,notes:$('outcomeNotes').value.trim(),savedAt:new Date().toISOString()};save('outcomes',state.outcomes);$('modal').close();render();toast('Demo outcome saved locally. No call was placed.');
    }
    if(form.id==='researchForm'){
      event.preventDefault();const p=data.inventory.find(r=>r.id===$('researchProduct').value),market=$('researchMarket').value.trim();
      if(!p)return;
      showModal('Your research brief is ready',`<p><strong>${e(p.name)}</strong> · ${e(p.id)}<br>Supplied catalog price: ${money(p.price,false)}${market?`<br>Target market: ${e(market)}`:''}</p><div class="price-record">${icon('info')}<p>No competitor research was performed. Configure Anakin to collect prices with source URLs and timestamps, normalize comparable pack sizes, then review pricing options with the Growth Simulator.</p></div>`,`<button class="btn-secondary" data-integration="Anakin">Anakin setup</button><a href="/growth" data-route="/growth" class="btn-primary">Explore what-if ${icon('arrow-right')}</a>`);
    }
  });
  document.addEventListener('keydown',event=>{if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openSearch();}});
  $('openSearch').addEventListener('click',openSearch);$('closeSearch').addEventListener('click',()=>$('searchDialog').close());
  $('notifications').addEventListener('click',()=>data&&notifications());
  $('mobileMenu').addEventListener('click',()=>{$('sidebar').classList.add('open');$('mobileShade').classList.add('show');});
  $('mobileShade').addEventListener('click',closeMobile);
  $('themeToggle').addEventListener('click',()=>{const dark=document.body.classList.toggle('dark');save('dark',dark);$('themeToggle').innerHTML=icon(dark?'sun':'moon');$('themeToggle').setAttribute('aria-label',dark?'Switch to light theme':'Switch to dark theme');});
  for(const id of ['searchDialog','modal'])$(id).addEventListener('click',event=>{if(event.target===$(id)){const b=$(id).getBoundingClientRect();if(event.clientX<b.left||event.clientX>b.right||event.clientY<b.top||event.clientY>b.bottom)$(id).close();}});
  window.addEventListener('popstate',()=>navigate(location.pathname.replace(/\/$/,'')||'/',{push:false}));
  document.addEventListener('pointerover',chartHover);document.addEventListener('focusin',chartHover);
  document.addEventListener('pointerout',event=>{if(event.target.classList?.contains('chart-hit-area'))document.querySelectorAll('.chart-tooltip').forEach(el=>{el.hidden=true;});});
  document.addEventListener('focusout',event=>{if(event.target.classList?.contains('chart-hit-area'))document.querySelectorAll('.chart-tooltip').forEach(el=>{el.hidden=true;});});
}
function chartHover(event) {
  const hit=event.target;if(!hit.classList?.contains('chart-hit-area')||!data)return;
  const id=hit.dataset.chart;
  let rows=id==='purchase'?data.purchaseSeries:data.salesSeries,configs=id==='purchase'?purchaseConfigs:salesConfigs;
  if(id==='revenue'&&state.chartRange==='recent')rows=rows.slice(-2);
  const i=Number(hit.dataset.point),row=rows[i],wrap=hit.closest('.line-chart-container'),tip=wrap?.querySelector('.chart-tooltip');if(!row||!tip)return;
  tip.innerHTML=`<small>${e(row.label)}</small>${configs.map(c=>`<p>${c.label}: ${money(row[c.key])}</p>`).join('')}`;
  tip.hidden=false;tip.style.left=`${Math.max(18,Math.min(82,8+i/Math.max(rows.length-1,1)*86))}%`;tip.style.top='35px';
}
async function boot() {
  hydrateIcons();bindEvents();initCallControls();setProfile();
  if(stored('dark',false)){document.body.classList.add('dark');$('themeToggle').innerHTML=icon('sun');}
  try {
    let response=await fetch('/data/dashboard.demo.json');if(!response.ok)throw new Error('Data could not be loaded');
    data=await response.json();
    if(!data.snapshot||!Array.isArray(data.salesSeries)||!data.inventory)throw new Error('Imported data is incomplete');
    $('navOverdue').textContent=String(totals(data).overdueCount);
    if(!routes.some(r=>r.path===state.path))state.path='/';
    render();
  } catch(error) {
    $('app').innerHTML=`<div class="error-state"><h2>We couldn’t load the dashboard dataset.</h2><p>${e(error.message)}.<br>Please refresh or check the local/demo data file.</p><button class="btn-primary" id="retryLoad">Try again ${icon('arrow-right')}</button></div>`;
    $('retryLoad').addEventListener('click',()=>location.reload());
  }
}
boot();
