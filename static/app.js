/* ═══════════ MannaCrew MVP frontend (API-driven) ═══════════ */
const API = "";
const ROLES_K = ["Commis 1","Commis 2","Chef de Partie (CDP)","Sous Chef","Head Chef"];
const ROLES_S = ["Steward","Senior Steward","Captain","Supervisor","Restaurant Manager"];
const CITIES = ["Bengaluru","Mumbai","Delhi NCR","Hyderabad","Chennai","Pune","Goa","Kolkata"];
let me = null, interviewId = null, answers = 0, hireTarget = null, aiMode = "demo";

async function api(path, method="GET", body=null){
  const r = await fetch(API+path, {method, headers:{"Content-Type":"application/json"},
    body: body?JSON.stringify(body):null});
  if(!r.ok) throw new Error((await r.json()).detail || r.statusText);
  return r.json();
}

/* ─ nav / views ─ */
const CAND_STEPS = ["Register","CV","AI interview","Report","Verified"];
let candStep = 1;
function setMode(m){
  document.getElementById('cand').classList.toggle('hidden', m!=='c');
  document.getElementById('emp').classList.toggle('hidden', m!=='e');
  document.getElementById('modeC').classList.toggle('on', m==='c');
  document.getElementById('modeE').classList.toggle('on', m==='e');
  if(m==='e'){ renderResults(); renderRequests(); }
}
function go(id, step){
  ['s-reg','s-cv','s-int','s-rep','s-done'].forEach(s=>document.getElementById(s).classList.add('hidden'));
  document.getElementById(id).classList.remove('hidden');
  candStep = step; renderStepper();
  window.scrollTo({top:0,behavior:'smooth'});
}
function renderStepper(){
  const el = document.getElementById('stepper'); el.innerHTML='';
  CAND_STEPS.forEach((s,i)=>{
    const n=i+1;
    const d=document.createElement('div');
    d.className='step'+(n===candStep?' on':n<candStep?' done':'');
    d.innerHTML=`<span class="dot">${n<candStep?'✓':n}</span>${s}`;
    el.appendChild(d);
    if(n<CAND_STEPS.length){const l=document.createElement('div');l.className='step-line';el.appendChild(l);}
  });
}
function v(id){return document.getElementById(id).value.trim()}

/* ─ candidate flow ─ */
async function doRegister(){
  const name=v('f-name'), phone=v('f-phone'), role=v('f-role'), city=v('f-city'), exp=v('f-exp');
  const err=document.getElementById('reg-err'); err.innerHTML='';
  if(!name||!phone||!exp){ err.innerHTML='<div class="err">Please fill your name, phone and years of experience to continue.</div>'; return; }
  try{
    const res = await api('/api/register','POST',{name,phone,role,city,exp:Number(exp),org:v('f-org'),summary:''});
    me={id:res.candidate_id,name,phone,role,city,exp:Number(exp),org:v('f-org'),summary:'',cvName:''};
    go('s-cv',2);
  }catch(e){ err.innerHTML=`<div class="err">Couldn't register: ${e.message}</div>`; }
}
function cvChosen(inp){
  const f = inp.files[0]; if(!f) return;
  me.cvName = f.name;
  document.getElementById('upl').classList.add('has');
  document.getElementById('upl-txt').innerHTML=`<b style="color:var(--emerald-d)">✓ ${f.name}</b><br><span class="note">Attached to your profile</span>`;
  if(f.type==='text/plain'){ f.text().then(t=>{ if(!v('f-summary')) document.getElementById('f-summary').value=t.slice(0,1200); }); }
}
function bubble(text, who){
  const c=document.getElementById('chat');
  const d=document.createElement('div'); d.className='msg '+who; d.textContent=text;
  c.appendChild(d); c.scrollTop=c.scrollHeight;
}
function typing(on){
  const c=document.getElementById('chat');
  let t=document.getElementById('typing');
  if(on&&!t){ t=document.createElement('div'); t.id='typing'; t.className='typing'; t.textContent='Interviewer is typing…'; c.appendChild(t); c.scrollTop=c.scrollHeight;}
  if(!on&&t) t.remove();
}
function setSend(on){ document.getElementById('send-btn').disabled=!on; document.getElementById('chat-in').disabled=!on; }
function updateQCount(n,done){ document.getElementById('qcount').textContent = done ? 'Interview complete' : `Question ${n} of 5`; }

async function startInterview(){
  me.summary = v('f-summary');
  const err=document.getElementById('cv-err'); err.innerHTML='';
  if(!me.summary && !me.cvName){ err.innerHTML='<div class="err">Add a CV or a short experience summary so your interviewer knows your background.</div>'; return; }
  try{
    await api(`/api/candidates/${me.id}/summary`,'POST',{summary:me.summary});
    go('s-int',3);
    document.getElementById('int-title').textContent = `${me.role} interview — ${me.name.split(' ')[0]}`;
    document.getElementById('chat').innerHTML=''; answers=0;
    typing(true); setSend(false);
    const res = await api('/api/interview/start','POST',{candidate_id:me.id});
    interviewId = res.interview_id; aiMode = res.mode;
    typing(false);
    if(aiMode==='demo') toast('Interview running in demo mode');
    bubble(res.question,'ai'); setSend(true); updateQCount(1,false);
  }catch(e){
    typing(false);
    document.getElementById('int-err').innerHTML=`<div class="err">Couldn't start the interview: ${e.message}</div>`;
  }
}
async function sendAnswer(){
  const inp=document.getElementById('chat-in'); const t=inp.value.trim();
  if(!t||!interviewId) return;
  bubble(t,'me'); inp.value=''; answers++;
  typing(true); setSend(false);
  document.getElementById('int-err').innerHTML='';
  try{
    const res = await api('/api/interview/answer','POST',{interview_id:interviewId,text:t});
    typing(false);
    bubble(res.reply,'ai');
    updateQCount(res.question_no, res.done);
    if(res.done){
      me.report = res.report; me.ts = Date.now();
      setTimeout(()=>{ renderReport(); go('s-rep',4); }, 900);
    } else setSend(true);
  }catch(e){
    typing(false); setSend(true);
    document.getElementById('int-err').innerHTML=`<div class="err">Connection issue — press Send to retry. (${e.message})</div>`;
  }
}

/* ─ report & card ─ */
function checkSVG(s){return `<svg width="${s}" height="${s}" viewBox="0 0 20 20" fill="none"><circle cx="10" cy="10" r="10" fill="#10B981"/><path d="M6 10.2l2.6 2.6L14 7.4" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>`}
function metricHTML(lbl,val){
  return `<div class="metric"><div class="lbl">${lbl}</div><div class="val">${val}%</div><div class="bar"><i style="width:${val}%"></i></div></div>`;
}
function reportHTML(p){
  const r=p.report;
  return `
  <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px">
    <div>
      <span class="vbadge">${checkSVG(12)} MannaVerified™</span>
      <h2 style="margin-top:10px">${p.name}</h2>
      <div class="note">${p.role} · ${p.city} · ${p.exp} yrs experience${p.org?` · ${p.org}`:''}</div>
    </div>
    <div style="text-align:center;background:var(--navy);color:#fff;border-radius:12px;padding:12px 22px">
      <div style="font-size:10.5px;color:#94A3B8">AI Interview</div>
      <div style="font-family:Manrope;font-weight:800;font-size:30px;color:var(--emerald)">${r.overall}%</div>
    </div>
  </div>
  <div class="metrics">
    ${metricHTML('Communication',r.communication)}
    ${metricHTML('Experience match',r.experience_match)}
    ${metricHTML('Leadership',r.leadership)}
    ${metricHTML(r.domain_label,r.domain_value)}
  </div>
  <div class="grid2">
    <div><label>Strengths</label><div class="tags">${r.strengths.map(s=>`<span class="tag good">✓ ${s}</span>`).join('')}</div></div>
    <div><label>Needs improvement</label><div class="tags">${r.needs_improvement.map(s=>`<span class="tag dev">${s}</span>`).join('')}</div></div>
  </div>
  <div class="rec">${checkSVG(18)}<div><b>Employer recommendation · Confidence: ${r.confidence}</b><br>${r.recommendation}</div></div>
  <div class="note" style="margin-top:14px">Verified by AI interview · MannaCrew AI · ${new Date(p.ts||Date.now()).toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric'})}${r.mode==='demo'?' · <b>Demo scoring</b> — connect an API key for live MannaCrew AI scoring':''}</div>`;
}
function renderReport(){ document.getElementById('rep-body').innerHTML = reportHTML(me); }
function mannaCardHTML(p){
  const r=p.report;
  return `<div class="mcard">
    <div class="top"><span class="mv">${checkSVG(16)} MannaVerified™</span><span class="id">ID ${(p.id||'').slice(-4).toUpperCase()}-${String(1000+Math.floor((p.ts||0)%9000))}</span></div>
    <div style="display:flex;justify-content:space-between;align-items:flex-start">
      <div><div class="name">${p.name}</div><div class="role">${p.role} · ${p.city}</div></div>
      <div class="scorebox"><div class="lbl">AI Interview</div><div class="val">${r.overall}%</div></div>
    </div>
    <div class="skills">${r.strengths.slice(0,4).map(s=>`<span class="skill">${checkSVG(11)} ${s}</span>`).join('')}</div>
    <div class="foot"><span>Verified by AI + expert assessment</span><span class="valid">VALID · ${new Date().getFullYear()}</span></div>
  </div>`;
}
function finishProfile(){
  document.getElementById('done-card').innerHTML = mannaCardHTML(me);
  go('s-done',5);
  toast('Your verified profile is live');
}

/* ─ employer side ─ */
function initFilters(){
  const rs=document.getElementById('q-role');
  [...ROLES_K,...ROLES_S].forEach(r=>{const o=document.createElement('option');o.textContent=r;rs.appendChild(o);});
  const cs=document.getElementById('q-city');
  CITIES.forEach(c=>{const o=document.createElement('option');o.textContent=c;cs.appendChild(o);});
}
async function renderResults(){
  const params = new URLSearchParams({q:v('q-text'), role:v('q-role'), city:v('q-city'), min_score:v('q-min')});
  const el=document.getElementById('results');
  try{
    const list = await api('/api/profiles?'+params.toString());
    if(!list.length){ el.innerHTML=`<div class="empty" style="grid-column:1/-1"><h3>No verified professionals match</h3>Widen your filters — or check back soon as new professionals complete verification daily.</div>`; return; }
    el.innerHTML = list.map(p=>`
      <div class="pcard">
        <div class="head">
          <div><div class="nm">${p.name}</div><div class="rl">${p.role}</div></div>
          <div style="text-align:right"><div class="sc">${p.report.overall}%</div><div style="font-size:10px;color:var(--muted)">AI Interview</div></div>
        </div>
        <span class="vbadge">${checkSVG(11)} MannaVerified™</span>
        <div class="meta"><span>${p.city}</span><span>${p.exp} yrs exp</span><span>Confidence: ${p.report.confidence}</span></div>
        <div style="display:flex;gap:8px">
          <button class="btn btn-ghost" style="padding:9px 14px;font-size:13px" onclick="openProfile('${p.id}')">View report</button>
          <button class="btn btn-navy" style="padding:9px 14px;font-size:13px" onclick="openHire('${p.id}','${p.name.replace(/'/g,"\\'")}','${p.role.replace(/'/g,"\\'")}')">Request to hire</button>
        </div>
      </div>`).join('');
  }catch(e){ el.innerHTML=`<div class="empty" style="grid-column:1/-1"><h3>Couldn't load profiles</h3>${e.message}</div>`; }
}
async function openProfile(id){
  try{
    const p = await api('/api/profiles/'+id);
    document.getElementById('modal-p-body').innerHTML = `
      <div style="display:flex;justify-content:flex-end"><button class="btn btn-ghost" style="padding:6px 12px" onclick="closeModal('modal-p')">✕</button></div>
      ${reportHTML(p)}
      <div style="margin-top:20px;display:flex;justify-content:flex-end"><button class="btn btn-em" onclick="closeModal('modal-p');openHire('${p.id}','${p.name.replace(/'/g,"\\'")}','${p.role.replace(/'/g,"\\'")}')">Request to hire ${p.name.split(' ')[0]}</button></div>`;
    document.getElementById('modal-p').classList.remove('hidden');
  }catch(e){ toast('Could not open profile'); }
}
function openHire(id,name,role){
  hireTarget={id,name,role};
  document.getElementById('hire-title').textContent=`Send hiring request — ${name}`;
  document.getElementById('h-pos').value=role;
  document.getElementById('modal-h').classList.remove('hidden');
}
async function sendHire(){
  const org=v('h-org'), contact=v('h-contact');
  if(!org||!contact){ toast('Add your outlet name and contact to send'); return; }
  try{
    await api('/api/hire','POST',{cand_id:hireTarget.id,org,contact,position:v('h-pos'),start:v('h-start'),msg:v('h-msg')});
    closeModal('modal-h'); renderRequests();
    toast(`Hiring request sent to ${hireTarget.name}`);
    ['h-org','h-contact','h-msg','h-start'].forEach(i=>document.getElementById(i).value='');
  }catch(e){ toast('Could not send request: '+e.message); }
}
async function renderRequests(){
  const el=document.getElementById('req-list');
  try{
    const requests = await api('/api/requests');
    if(!requests.length){ el.innerHTML='<p class="note">No requests yet. Open a profile and send a hiring request.</p>'; return; }
    el.innerHTML = requests.map(r=>`
      <div style="display:flex;justify-content:space-between;align-items:center;padding:13px 0;border-bottom:1px solid var(--border);gap:12px;flex-wrap:wrap">
        <div><b style="color:var(--navy)">${r.cand_name}</b> · ${r.role}<div class="note">${r.org}${r.start?` · starts ${r.start}`:''}</div></div>
        <span class="vbadge" style="background:#EFF6FF;border-color:#BFDBFE;color:#1D4ED8">● ${r.status}</span>
      </div>`).join('');
  }catch(e){ el.innerHTML=`<p class="note">Couldn't load requests: ${e.message}</p>`; }
}

/* ─ utils ─ */
function closeModal(id){ document.getElementById(id).classList.add('hidden'); }
function toast(msg){
  const t=document.createElement('div'); t.className='toast'; t.innerHTML=checkSVG(15)+msg;
  document.body.appendChild(t); setTimeout(()=>t.remove(),2800);
}

/* init */
(async function(){
  renderStepper(); initFilters();
  try{ const h = await api('/api/health'); aiMode=h.ai; }catch(e){}
})();
