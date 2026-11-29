import {icon} from './icons.js';
import {escapeHtml as e} from './charts.js';

const agentInfo = {
  collections: {name:'Meera',role:'Collections'},
  ledger: {name:'Priya',role:'Ledger & sales'},
  supplier: {name:'Aarav',role:'Supplier Intelligence'}
};
const phonePattern = /^\+[1-9]\d{7,14}$/;
const terminalStatuses = new Set(['completed','no-answer','busy','failed','canceled','stopped','error','balance-low']);
let session = null;
let current = null;
let dialog;
let pollTimer;
let recipientDraft = '';
let callerDraft = '';

async function api(path, options={}) {
  const response = await fetch(path, {credentials:'same-origin',cache:'no-store',...options});
  let result;
  try { result = await response.json(); }
  catch { throw new Error('The calling backend did not return a valid response. Refresh the page or check the server.'); }
  if (!response.ok) {
    const error = new Error(result.message || result.error?.message || (typeof result.error==='string'?result.error:'The calling request could not be completed.'));
    error.status=response.status;
    error.code=result.code;
    error.uncertain=result.uncertain===true;
    throw error;
  }
  return result;
}

async function getSession() {
  session = await api('/api/calls/session');
  return session;
}

function setMessage(text, tone='') {
  const el=document.getElementById('callMessage');
  if (!el) return;
  el.className=`call-message ${tone}`;
  el.textContent=text;
  el.hidden=!text;
}

function stopPolling() {
  clearTimeout(pollTimer);
  pollTimer=null;
}

function renderAccess() {
  if (!current || !dialog.open) return;
  const access=document.getElementById('callAccess');
  const place=document.getElementById('placeAgentCall');
  if (!session) {
    access.innerHTML='<p>Checking secure calling access…</p>';
    place.disabled=true;
    return;
  }
  if (!session.authenticated) {
    access.innerHTML='<p>Sign in with your Manus account before starting a billable call.</p><button type="button" class="btn-secondary" id="callSignIn">Sign in securely</button>';
    place.disabled=true;
  } else if (!session.authorized) {
    access.innerHTML='<p>This account is not authorized for calling. Only the configured project owner can use the Bolna account.</p>';
    place.disabled=true;
  } else if (!session.configured || session.agents?.some(a=>a.key===current.agent && a.configured===false)) {
    access.innerHTML='<p>The server is missing a required calling configuration. Complete the protected project settings before making calls.</p>';
    place.disabled=true;
  } else {
    access.innerHTML='<p>Secure owner access verified. The API key stays on the server.</p>';
    place.disabled=!!current.submitted;
  }
}

export async function openAgentCall(agent, context={}) {
  if (!agentInfo[agent]) return;
  stopPolling();
  document.getElementById('modal')?.close();
  current={agent,context,requestId:crypto.randomUUID(),submitted:false,executionId:null,polls:0};
  const info=agentInfo[agent];
  const prefill=typeof context.phone==='string' && phonePattern.test(context.phone.trim())?context.phone.trim():recipientDraft;
  dialog.innerHTML=`<div class="modal-body call-body"><div class="modal-header"><div><span class="call-eyebrow">BOLNA VOICE CALL</span><h2>Talk with ${info.name}</h2></div><button type="button" class="icon-button" id="closeAgentCall" aria-label="Close call dialog">${icon('close')}</button></div><p>${info.role} · A real phone conversation, not browser voice.</p><div class="call-access" id="callAccess"><p>Checking secure calling access…</p></div><form id="agentCallForm"><div class="field"><label for="callRecipient">Phone number to call</label><input id="callRecipient" type="tel" autocomplete="off" inputmode="tel" maxlength="16" value="${e(prefill)}" placeholder="+ country code and phone number" required pattern="\\+[1-9][0-9]{7,14}"><small>Use your own number to speak with ${info.name}, or an authorized recipient’s number. Include the +country code.</small></div><div class="field"><label for="callFrom">Calling-from number (optional for the current carrier)</label><input id="callFrom" type="tel" autocomplete="off" inputmode="tel" maxlength="16" value="${e(callerDraft)}" placeholder="Your connected carrier number"><small>The agents currently use their Bolna carrier configuration. A Vonage/SIP trunk requires its registered calling-from number; this page does not change the carrier.</small></div><label class="call-consent"><input id="callConsent" type="checkbox" required><span>I authorize this call to the number shown and have the recipient’s permission. Bolna and carrier charges may apply.</span></label><div id="callMessage" class="call-message" role="status" aria-live="polite" hidden></div><div id="callTracking" class="call-tracking" hidden></div><div class="modal-actions"><button type="button" class="btn-secondary" id="cancelAgentCall">Close</button><button type="submit" class="btn-primary" id="placeAgentCall" disabled>${icon('phone')}Place call</button></div></form><p class="call-footnote">Opening this dialog does not place a call. Only “Place call” sends the request. No automatic redials are performed. Closing this dialog does not cancel an already requested call; call audio runs on the recipient’s phone.</p></div>`;
  if(!dialog.open) dialog.showModal();
  try { await getSession();renderAccess(); }
  catch(error) { setMessage(error.message,'error'); }
}

async function signIn() {
  const button=document.getElementById('callSignIn');
  if(button)button.disabled=true;
  try {
    const result=await api('/api/oauth/start',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({origin:location.origin})
    });
    if(typeof result.url!=='string'||!/^https?:\/\//.test(result.url))throw new Error('Secure login URL is unavailable.');
    window.location.assign(result.url);
  } catch(error) {
    setMessage(error.message,'error');if(button)button.disabled=false;
  }
}

async function submitCall(event) {
  event.preventDefault();
  if(!current || current.submitted)return;
  const recipient=document.getElementById('callRecipient').value.trim();
  const from=document.getElementById('callFrom').value.trim();
  const consent=document.getElementById('callConsent').checked;
  if(!phonePattern.test(recipient)||(from&&!phonePattern.test(from))) {
    setMessage('Use international phone format: + followed by country code and 8–15 digits in total.','error');
    return;
  }
  if(!consent) { setMessage('Please authorize the call before placing it.','error');return; }
  const request=current;
  const button=document.getElementById('placeAgentCall');
  button.disabled=true;
  setMessage('Verifying secure access…');
  try {
    const access=await getSession();
    if(!access.authenticated||!access.authorized||!access.configured||!access.csrfToken) {
      renderAccess();throw new Error('Secure owner access and server configuration are required before calling.');
    }
    request.submitted=true;
    recipientDraft=recipient;callerDraft=from;
    setMessage('Submitting one call request. Please wait; do not redial.');
    const safeContext={};
    for(const key of ['invoice','name','amount','supplierId']) {
      const value=request.context[key];
      if((typeof value==='string' && value.trim()) || (typeof value==='number' && Number.isFinite(value)))safeContext[key]=value;
    }
    const result=await api('/api/calls',{
      method:'POST',headers:{'Content-Type':'application/json','X-Vyapaar-CSRF':access.csrfToken},
      body:JSON.stringify({agent:request.agent,recipientPhone:recipient,fromPhone:from,consent:true,requestId:request.requestId,context:safeContext})
    });
    request.executionId=result.executionId||result.execution_id;
    if(!request.executionId)throw new Error('The provider response had no call ID. Check Bolna call history before trying again.');
    if(current!==request || !dialog.open)return;
    document.getElementById('callRecipient').readOnly=true;
    document.getElementById('callFrom').readOnly=true;
    document.getElementById('callConsent').disabled=true;
    button.innerHTML=`${icon('check')}Call requested`;
    setMessage('The call was accepted by Bolna. Answer the recipient phone when it rings.','success');
    showStatus(result.status||'queued');
    pollTimer=setTimeout(()=>pollStatus(request),5000);
  } catch(error) {
    if(current!==request || !dialog.open)return;
    setMessage(`${error.message}${request.submitted?' No automatic retry was sent. Check Bolna call history before making another call.':''}`,'error');
    if(!request.submitted)button.disabled=false;
    else button.innerHTML=`${icon('info')}Request sent · do not redial`;
  }
}

function showStatus(status,duration) {
  const tracking=document.getElementById('callTracking');
  if(!tracking||!current)return;
  const labels={queued:'Queued',initiated:'Dialing',ringing:'Phone ringing','in-progress':'Conversation in progress','call-disconnected':'Disconnected · finalizing',completed:'Completed','no-answer':'No answer',busy:'Line busy',failed:'Call failed',canceled:'Canceled',stopped:'Stopped',error:'Provider error','balance-low':'Insufficient Bolna balance'};
  tracking.hidden=false;
  tracking.innerHTML=`<span class="pill ${status==='completed'?'lime':''}">${e(labels[status]||status)}</span><p>Call ID: <code>${e(current.executionId)}</code>${typeof duration==='number'?`<br>Conversation duration: ${e(Math.round(duration))} seconds`:''}</p><small>Status is retrieved from Bolna. This does not automatically mark invoices as paid or update supplier records.</small>`;
}

async function pollStatus(request) {
  if(current!==request || !dialog.open || !request.executionId)return;
  try {
    const result=await api(`/api/calls/${encodeURIComponent(request.executionId)}`);
    if(current!==request || !dialog.open)return;
    showStatus(result.status,result.duration);
    request.polls++;
    if(result.terminal===true || terminalStatuses.has(result.status)) {
      stopPolling();return;
    }
    if(request.polls>=180) {
      setMessage('Status tracking paused after 15 minutes. Check Bolna call history for the final result.');stopPolling();return;
    }
    pollTimer=setTimeout(()=>pollStatus(request),5000);
  } catch(error) {
    if(current===request && dialog.open)setMessage(`Status lookup stopped: ${error.message} Check Bolna call history; no new call was sent.`,'error');
    stopPolling();
  }
}

export function initCallControls() {
  if(document.getElementById('agentCallDialog'))return;
  dialog=document.createElement('dialog');dialog.id='agentCallDialog';dialog.className='modal agent-call-dialog';document.body.append(dialog);
  document.addEventListener('click',event=>{
    const button=event.target.closest('[data-call-agent]');
    if(!button)return;
    event.preventDefault();
    const context={phone:button.dataset.callPhone||'',name:button.dataset.callName||'',invoice:button.dataset.callInvoice||'',supplierId:button.dataset.callSupplier||''};
    if(button.dataset.callAmount)context.amount=Number(button.dataset.callAmount);
    openAgentCall(button.dataset.callAgent,context);
  });
  dialog.addEventListener('click',event=>{
    if(event.target.closest('#closeAgentCall,#cancelAgentCall'))dialog.close();
    if(event.target.closest('#callSignIn'))signIn();
  });
  dialog.addEventListener('submit',event=>{if(event.target.id==='agentCallForm')submitCall(event);});
  dialog.addEventListener('close',()=>{stopPolling();current=null;});
}
