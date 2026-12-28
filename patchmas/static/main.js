import {sweater, emblem} from './knit.js'
import {icon} from './icons.js'

const $ = selector => document.querySelector(selector)
const $$ = selector => [...document.querySelectorAll(selector)]
const escapeHTML = text => String(text).replace(/[&<>"']/g, c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))
const date = value => new Intl.DateTimeFormat('en-US', {
  year:'numeric',month:'short',day:'numeric',timeZone:'UTC'
}).format(new Date(value))
const timestamp = value => date(value) + ' · ' + value.slice(11,19) + ' UTC'
const sourceLabel = {demo:'Offline replay', public:'Public API', sprite:'Sprite · GitHub'}
const statuses = {urgent:'Priority', watch:'Watch', quiet:'Quiet', reviewed:'Reviewed'}
const pending = i => i.status==='watch' || i.status==='urgent'
const primary = i => i.findings[0]
const caption = i => `${i.name} ${i.tag} · ${riskName(i)}`
const verb = (count,word) => `${count} ${word}${count===1?'':'s'}`
const state = {page:'inbox', tab:'review', selected:null, earlier:null, lights:true,trial:'3.10',origin:null}
let data, busy=false, toastTimer

$('#brief').insertAdjacentHTML('afterbegin',icon('down'))
$('#receipt').insertAdjacentHTML('afterbegin',icon('receipt'))
$('#lights').insertAdjacentHTML('afterbegin',icon('light'))
$('#snow').innerHTML = Array.from({length:18},(_,i)=>`<b class="flake f${i}"></b>`).join('')

function notice(message,sticky=false) {
  clearTimeout(toastTimer)
  const box=$('#toast')
  box.textContent=message
  box.hidden=false
  if(!sticky) toastTimer=setTimeout(()=>box.hidden=true,3600)
}
function enter(page='inbox',selected=null,earlier=null) {
  if(!busy)$('#toast').hidden=true
  state.earlier=earlier
  state.page=page
  state.selected=selected
  render()
  const h=$('#panel h1')
  h?.focus({preventScroll:true})
  if(matchMedia('(max-width: 850px)').matches) {
    $('#workspace').scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'})
  } else if(window.scrollY>120) {
    window.scrollTo({top:0,behavior:'instant'})
  }
}

const rank = v => Number(String(v).split('.')[1])
const below = (i, runtime) => !!i.packageEvidence?.minimum && rank(runtime) < rank(i.packageEvidence.minimum)
const minimumCount = v => data.items.filter(i => below(i,v)).length
const unknown = i => !i.packageEvidence?.minimum || i.packageEvidence.state==='hold'
const fileWarning = i => i.packageEvidence?.state==='below'
const terms = {urgent:'Priority',watch:'Watch',quiet:'Quiet',reviewed:'Reviewed',runtime:'Python'}
function allItems() { return data.items.filter(i=>!i.unavailable) }
function visual(i) {
  if(i.status==='reviewed'||i.unavailable||i.diff) return i.status
  if(fileWarning(i)&&i.noteStatus!=='urgent') return 'watch'
  return i.status
}
function riskName(i) {
  return visual(i)==='watch' && fileWarning(i) ? terms.runtime : statuses[i.status]
}
function loadReport(raw) {
  for(const i of raw.items) {
    i.noteStatus=i.status
    i.status=i.reviewStatus??i.status
    i.priority=i.reviewPriority??i.priority
  }
  return raw
}
function chartCards() {
  return allItems().map(i=>{
    if(state.page==='compare') {
      const tone=unknown(i)?'quiet':below(i,state.trial)?'urgent':'reviewed'
      return {...i,status:tone}
    }
    return {...i,status:visual(i)}
  })
}
function chartRedraw(){
  sweater($('#knit'),chartCards(),state.selected,state.lights)
}
function renderChart() {
  const cards=chartCards(), comparing=state.page==='compare'
  const info=i=>comparing?`${i.name} ${i.tag} · ${unknown(i)?'Unknown':below(i,state.trial)?'Below minimum':'Meets minimum'}`:caption(i)
  $('#chartstat').textContent=comparing?`Preview · Python ${state.trial}`:
      `${verb(data.prefs.repos.length,'project')}   ·   ${verb(cards.length,'release')}`
  const leg=$('.legend')
  leg.innerHTML=comparing?
    '<span class="urgent">Below</span><span class="reviewed">Meets minimum</span><span class="quiet">Unknown</span>':
    '<span class="urgent">Priority</span><span class="watch">Watch</span><span class="quiet">Quiet</span><span class="reviewed">Reviewed</span>'
  chartRedraw()
  $('#patches').innerHTML=cards.map((i,n)=>
    `<button class="patch p${n} ${state.selected===i.key?'selected':''} ${i.reopened?'rewound':''}" data-action="detail" data-key="${escapeHTML(i.key)}"
     aria-label="Inspect ${escapeHTML(info(i))}" aria-pressed="${state.selected===i.key}"></button>`
  ).join('')
  const current = cards.find(i=>i.key===state.selected)
  const tip=$('#hoverlabel')
  const standard=comparing?'Preview only · Saved stack unchanged':current ? info(current) : 'Pick a patch to inspect a release'
  tip.textContent=standard
  $$('.patch').forEach((btn,n)=>{
    for(const event of ['focus','pointerenter']) btn.addEventListener(event,()=>{
      tip.textContent=info(cards[n])
      for(const el of $$('.row,.matrixRow')) el.classList.toggle('linked',el.dataset.key===cards[n].key)
    })
    for(const event of ['blur','pointerleave']) btn.addEventListener(event,()=>{
      tip.textContent=standard
      $$('.linked').forEach(el=>el.classList.remove('linked'))
    })
  })
}

function shortReason(i){
  if(i.unavailable) return 'Release could not be verified'
  if(i.diff) return i.diff.reason
  if(fileWarning(i)&&i.noteStatus!=='urgent'){
    const min=i.packageEvidence.minimum
    return `Files need Python ${min}+`+(i.noteStatus==='watch'?' · '+primary(i).title:'')
  }
  if(unknown(i)&&i.noteStatus==='quiet')return 'Check file requirements manually'
  return primary(i).title
}
function row(i) {
  const idx=allItems().indexOf(i)
  const flagged=i.status!=='reviewed' && (i.reopened || i.diff)
  return `<button class="row ${visual(i)}" data-action="detail" data-key="${escapeHTML(i.key)}">
    <span class="swatch" data-index="${idx}"></span>
    <span class="copy"><span class="repo">${escapeHTML(i.name)} <code>${escapeHTML(i.tag)}</code>
    ${flagged?`<span class="revision">${i.reopened?'Reopened':'Edited'}</span>`:''}</span>
    <span class="topic">${escapeHTML(shortReason(i))}</span></span>
    <span class="state">${riskName(i)}</span>${icon('next')}
  </button>`
}

function demoControl() {
  if(data.mode!=='demo') {
    const last=data.last
    return `<section class="pulse"><div><strong>Latest check · ${last.calls} requests</strong>
      <p>${last.new} new · ${last.edited} edited · ${last.reopened} reopened</p>
      ${last.verified?`<p>${last.verified} edits checked by ID.</p>`:''}</div>
      <button class="action" data-action="scan">${icon('scan')} Check again</button></section>`
  }
  if(!data.revealed) {
    const isRead=data.items.find(i=>i.key==='encode/httpx@0.29.0')?.status==='reviewed'
    return `<section class="pulse demo ${isRead?'ready':''}">
      <div><strong>${isRead?'HTTPX reviewed. Now change the note.':'What if a note changes later?'}</strong>
      <p>${isRead?'Simulate an edit under the same tag.':'Try a simulated edit to HTTPX 0.29.0.'}</p></div>
      <button class="action" ${isRead?'data-action="reveal"':'data-action="detail" data-guide="true" data-key="encode/httpx@0.29.0"'}>${icon(isRead?'replay':'open')} ${isRead?'Replay edit':'Review HTTPX'}</button></section>`
  }
  return `<section class="pulse"><div><strong>Replay complete</strong><p>HTTPX kept its tag. The wording changed.</p>
    </div><button class="minor" data-action="reset">${icon('scan')} Restart</button></section>`
}

function suggestRuntime() {
  const now=data.prefs.runtime
  const better=data.options.pythons.find(v=>rank(v)>rank(now)&&minimumCount(v)===0)
  return minimumCount(now)>0&&better?better:now==='3.9'?'3.10':'3.9'
}
function inbox() {
  const watched=data.items.filter(pending)
  const categories={
    review:['To review',watched],
    all:['All notes',data.items],
    done:['Reviewed',data.items.filter(i=>i.status==='reviewed')]
  }
  const n=watched.length
  const entries=categories[state.tab][1].slice().sort((a,b)=>
    (Number(pending(b))-Number(pending(a))) || b.priority-a.priority || b.published.localeCompare(a.published))
  const title=n?`<em>${n}</em> loose end${n===1?'':'s'}.`:'All sewn up.'
  const count=minimumCount(data.prefs.runtime)
  const message=!n?'Your review queue is clear.':count?`Python ${data.prefs.runtime} is too old for ${verb(count,'release')}.`:'These releases deserve a closer look.'
  return `<div class="intro"><h1 tabindex="-1">${title}</h1>
    <div class="leadline"><p>${message}</p>
    ${data.items.some(i=>!unknown(i))?`<button data-action="preview">Try ${suggestRuntime()} ${icon('open')}</button>`:''}</div></div>
    <div class="tabs" aria-label="Filter notes">
    ${Object.entries(categories).map(([key,[name,items]])=>`<button data-action="tab" data-tab="${key}"
     aria-pressed="${key===state.tab}">${name} <small>${items.length}</small></button>`).join('')}
    </div><div class="list">${entries.map(row).join('') || `<div class="empty">
      <h2>${state.tab==='done'?'No decisions yet.':'Nothing waiting.'}</h2>
      <p>${state.tab==='done'?'Reviewed snapshots will appear here.':'A changed release can reopen an old decision.'}</p>
      <button class="textlink" data-action="tab" data-tab="all">See all notes ${icon('open')}</button></div>`}</div>
    ${demoControl()}`
}

function difference(i) {
  const d=i.diff
  const sameText=d.before===i.digest
  const changedId=Number.isSafeInteger(d.beforeId)&&d.beforeId!==i.rid
  const changedTime=d.beforePublished&&d.beforePublished!==i.published
  const count=sameText?'<small>Note text unchanged</small>':`<code>+${d.added.count} −${d.removed.count}</code>`
  const part=(key,sign)=>d[key].lines.map(t=>`<code class="diff-${key}">${sign} ${escapeHTML(t)}</code>`).join('')
  const hidden = d.added.count+d.removed.count-d.added.lines.length-d.removed.lines.length
  return `<div class="difference">
    <div class="diffhead"><strong>${escapeHTML(d.reason)}</strong> ${count}</div>
    ${changedId?`<small>Public release ID</small><code>${escapeHTML(d.beforeId)} → ${escapeHTML(i.rid)}</code>`:''}
    ${changedTime?`<small>Published (UTC)</small><code class="datepair"><time>${escapeHTML(d.beforePublished)}</time> <span>→ ${escapeHTML(i.published)}</span></code>`:''}
    ${part('removed','−')}${part('added','+')}
    ${hidden>0?`<small>${hidden} additional changed lines. Inspect the source.</small>`:''}
    ${!sameText&&d.added.count+d.removed.count===0?'<small>Only line order changed in the text.</small>':''}
  </div>`
}
function forecast(i) {
  const plan=i.forecast
  if(!plan) return ''
  const title=plan.clears?'The runtime alert clears.':'A runtime alert remains.'
  const left=plan.remaining.length?'Other cues · '+plan.remaining.join(', '):'No other configured cue matched.'
  return `<details class="trial"><summary>What if I used Python ${escapeHTML(plan.runtime)}? ${icon('chevron')}</summary>
    <div><strong>${title}</strong><p>${escapeHTML(left)}</p>
      <small>Preview only · Your saved runtime is still Python ${escapeHTML(data.prefs.runtime)}.</small></div>
    </details>`
}
function olderEvent(e,i) {
  if(!e||!i||i.key!==e.key) return false
  // Existing archives can predate the addition of release metadata to events.
  return e.fingerprint!==i.digest.slice(0,12) ||
    (e.snapshot!=null && (e.snapshot!==i.version || e.release_id!==i.rid || e.published!==i.published))
}
function earlierNotice(i) {
  const e=state.earlier
  if(!olderEvent(e,i)) return ''
  return `<aside class="earlier" aria-label="Earlier activity">
    <strong>Earlier event · ${escapeHTML(e.fingerprint)}</strong>
    <p>You’re viewing the latest saved evidence. Review actions apply to this snapshot.</p>
    <button class="textlink" data-action="activity">${icon('back')} Back to activity</button></aside>`
}
function evidence(hit) {
  return hit?.quote?`<blockquote><span>L${hit.line}</span><code>${escapeHTML(hit.quote)}</code></blockquote>`:''
}
function matrix() {
  const v=state.trial, now=data.prefs.runtime
  const count=minimumCount(v), held=data.items.filter(unknown).length, base=minimumCount(now)
  function cell(i,r) {
    if(unknown(i))return '<span class="unmatched">Unknown</span>'
    return below(i,r)?'<span class="under">Below</span>':'<span class="meets">'+icon('ok')+' Meets</span>'
  }
  const entries=data.items.slice().sort((a,b)=>Number(below(b,now))-Number(below(a,now))||b.published.localeCompare(a.published))
  return `<div class="bar"><button class="back" data-action="end-preview">${icon('back')} ${state.origin?'Release':'Inbox'}</button>
    <span class="previewTag">Preview only</span></div>
    <h1 class="small" tabindex="-1">${rank(v)>rank(now)?'What if I upgrade?':'What if I switch?'}</h1>
    <div class="versions"><label for="trialVersion">Compare Python ${now} with</label>
      <select id="trialVersion" aria-label="Preview Python version">${data.options.pythons.map(x=>`<option value="${x}" ${v===x?'selected':''}>Python ${x}</option>`).join('')}</select></div>
    <div class="result ${count===0?'success':''}" role="status"><strong>${base} ${icon('open')} <b>${count}</b></strong>
      <div><b>Below file minimum</b><p>${held?verb(held,'release')+' still unmatched.':'All '+data.items.length+' versions matched to PyPI files.'}</p></div></div>
    <div class="matrix">
      <div class="matrixHead"><span>Release</span><span>Min.</span><span>${now} saved</span><span>${v} trial</span></div>
      ${entries.map(i=>`<button class="matrixRow" data-action="detail" data-key="${escapeHTML(i.key)}">
        <span>${escapeHTML(i.name)} <code>${escapeHTML(i.tag)}</code></span><span>${escapeHTML(i.packageEvidence?.minimum||'—')}</span>
        ${cell(i,now)}${cell(i,v)}</button>`).join('')}
    </div>
    <p class="disclaimer">Checks file minimums only. Your Python ${now} profile, alerts and review history stay unchanged.</p>
    <div class="buttons"><button class="action" data-action="end-preview">${icon('back')} End preview</button>
       <a class="minor" target="_blank" rel="noopener noreferrer" href="/labels">File evidence ${icon('out')}</a></div>`
}
function fileEvidence(i) {
  const e=i.packageEvidence
  if(unknown(i)) return '<div class="fileBox hold"><strong>File check pending</strong><p>No exact match in this PyPI snapshot. Verify this release manually.</p></div>'
  const enabled=e.state==='below'
  const headline=enabled?`Needs Python ${e.minimum}+`:`Meets the ${e.minimum} file minimum`
  const saved=data.prefs.runtime
  return `<section class="fileBox ${enabled?'underfloor':''}">
    <div class="fileTitle"><strong>${headline}</strong><small>Yours · ${saved}</small></div>
    ${e.files.map(f=>`<div class="artifact">
      <span>${icon('file')} ${escapeHTML(f.name)}</span><code>${escapeHTML(f.requires)}</code>
    </div>`).join('')}
    ${e.disagreement?`<p>The project description says ${escapeHTML(e.descriptionMinimum)}+. Both files say ${escapeHTML(e.minimum)}+.</p>`:''}
    <div class="fileBottom"><a href="${escapeHTML(e.url)}" target="_blank" rel="noopener noreferrer">PyPI snapshot · ${date(e.readUTC)} ${icon('out')}</a>
      <button data-action="preview">Try ${suggestRuntime()} ${icon('open')}</button></div>
  </section>`
}
function renderLabels() {
  const labels=data.packageIndex
  $('#packageLink').hidden=!labels
  if(labels) $('#packageCount').textContent='Python '+labels.runtime+'  ·  '+labels.below+' below minimum  ·  '+labels.held+' unmatched  ·  '+labels.contrasts+' with conflicting descriptions'
}
function detail(i) {
  const lead=primary(i)
  const review=i.status==='reviewed'
  const decision=review ? 'Undo review' : 'Mark reviewed'
  const quiet=i.noteStatus==='quiet' || (review&&lead.score===0)
  const story=data.mode==='demo'&&i.key==='encode/httpx@0.29.0'
  return `<div class="bar"><button class="back" data-action="back">${icon('back')} Inbox</button>
    <span class="state ${visual(i)}">${i.reopened&&!review?'Reopened':riskName(i)}</span></div>
    <h1 tabindex="-1" class="detailtitle">${escapeHTML(i.name)} <span>${escapeHTML(i.tag)}</span></h1>
    <div class="meta">${date(i.published)} · Snapshot ${i.version} · ${data.mode==='demo'?(i.diff?'Simulated edit':'Release excerpt'):'Release notes'}</div>
    ${earlierNotice(i)}
    ${i.diff?difference(i):''}
    ${i.double_read?'<p class="checked">Release list and detail agreed on this edit.</p>':''}
    ${quiet&&fileWarning(i)?'<p class="quietnote">The note raised no alert. Both files exclude your Python version.</p>':''}
    ${!i.diff?fileEvidence(i):''}
    <div class="buttons decisions">
      <button class="action" data-action="${review?'undo':'review'}" data-key="${escapeHTML(i.key)}">
        ${icon(review?'undo':'ok')} ${decision}</button>
      <a class="minor" href="${escapeHTML(i.url)}" target="_blank" rel="noopener noreferrer">GitHub source ${icon('out')}</a>
    </div>
    ${story&&!data.revealed&&review?demoControl():''}
    <div class="findings">${i.findings.map((hit,n)=>`<div class="finding">
      <h2>${escapeHTML(hit.kind==='quiet'?'Release note · '+hit.title:hit.title)}</h2><p>${escapeHTML(hit.why)}</p>
      ${evidence(hit)}${evidence(hit.related)}
      ${n===0?`<div class="suggestion"><strong>Next check</strong> ${escapeHTML(quiet&&fileWarning(i)?'Compare the file requirements against your deployment environment.':lead.action)}</div>${forecast(i)}`:''}
    </div>`).join('')}</div>
    ${i.diff?fileEvidence(i):''}
    <div class="fingerprint">SHA-256 &nbsp; ${i.diff&&i.diff.before!==i.digest?`${i.diff.before.slice(0,12)} → `:''}${i.digest.slice(0,12)} · ${verb(i.lines,'line')}</div>`
}

function settings() {
  const p=data.prefs
  return `<div class="bar"><button class="back" data-action="back">${icon('back')} Inbox</button></div>
    <h1 class="small" tabindex="-1">My stack</h1><p class="help">Keep priorities on this machine. Changes apply to the saved notes immediately.</p>
    <form id="preferences"><div class="choose">
     <label for="runtime">Python runtime</label>
     <select name="runtime" id="runtime">${data.options.pythons.map(v=>`<option ${p.runtime===v?'selected':''}>${v}</option>`).join('')}</select>
    </div>
    <fieldset><legend>Watch for mentions of</legend><div class="terms">
    ${data.options.topics.map(t=>`<label><input type="checkbox" name="topics" value="${escapeHTML(t)}" ${p.topics.includes(t)?'checked':''}>
        <span>${escapeHTML(t)}</span></label>`).join('')}</div></fieldset>
    <fieldset><legend>Public projects</legend>
       ${data.mode==='demo'?`<p>${p.repos.map(k=>escapeHTML(data.options.repos[k])).join(' · ')}</p>
       <p class="help">The replay uses fixed excerpts. Live modes can monitor up to three catalog projects.</p>`:
       `<div class="terms">${Object.entries(data.options.repos).map(([key,name])=>`<label>
        <input type="checkbox" name="repos" value="${escapeHTML(key)}" ${p.repos.includes(key)?'checked':''}>
        <span>${escapeHTML(name)}</span></label>`).join('')}</div>
       <p class="help">Changing the list checks the selected projects and drops unselected notes. Choose one to three.</p>`}
    </fieldset>
    <div class="buttons"><button class="action" type="submit">Save stack ${icon('ok')}</button>
    <button class="minor" type="button" data-action="back">Cancel</button></div></form>`
}
function activity() {
  return `<div class="bar"><button class="back" data-action="back">${icon('back')} Inbox</button></div>
    <h1 tabindex="-1" class="small">Activity</h1>
    <p class="help">${verb(data.checks,'check')} · ${verb(data.archive.length,'saved snapshot')} · ${data.mode==='demo'?'Offline replay':verb(data.last.calls,'GET request')+' last scan'}</p>
    <ol class="timeline">${data.events.map((e,index)=>{
      const current=data.items.find(i=>i.key===e.key)
      const old=olderEvent(e,current)
      return `<li><time>${timestamp(e.at)}</time>
        ${current?`<button class="event" data-action="detail" data-key="${escapeHTML(e.key)}"
          data-event="${index}"><span>${escapeHTML(e.text)}${old?` <span class="opens-latest">Opens latest</span>`:''}</span> ${icon('next')}</button>`:`<p>${escapeHTML(e.text)}</p>`}
        ${e.fingerprint?`<code>${escapeHTML(e.fingerprint)}</code>`:''}</li>`
    }).join('')}</ol>
    ${data.mode==='demo'?'<button class="minor" data-action="reset">Reset replay</button>':''}`
}

function render() {
  if(!data) return
  renderLabels()
  $('body').dataset.mode=data.mode
  $('#source').innerHTML=`${sourceLabel[data.mode]} ${icon('info')}`
  $('#sourcefoot').textContent = data.mode==='demo'?'Real release excerpts · Simulated edit timing · No remote reads':
      `${sourceLabel[data.mode]} · Checked ${timestamp(data.last.at)}`
  $$('nav button').forEach(el=>{
    const current=el.dataset.action===(['detail','compare'].includes(state.page)?'inbox':state.page)
    if(current) el.setAttribute('aria-current','page')
    else el.removeAttribute('aria-current')
  })
  renderChart()
  const item=data.items.find(i=>i.key===state.selected)
  const html=state.page==='compare'?matrix():state.page==='detail'&&item?detail(item):state.page==='stack'?settings():state.page==='activity'?activity():inbox()
  $('#panel').innerHTML=html
  $('#panel').dataset.page=state.page
  $$('.swatch').forEach(el=>{
    const idx=Number(el.dataset.index)
    if(idx>=0&&idx<6) el.append(emblem(idx,visual(allItems()[idx])))
    else el.innerHTML=icon('info')
  })
  $$('.row,.matrixRow').forEach(el=>{
    const corresponding=$$('.patch').find(b=>b.dataset.key===el.dataset.key)
    if(!corresponding) return
    for(const event of ['focus','pointerenter']) el.addEventListener(event,()=>corresponding.classList.add('focus'))
    for(const event of ['blur','pointerleave']) el.addEventListener(event,()=>corresponding.classList.remove('focus'))
  })
}
function dialog(title,message,actions='') {
  const el=$('#dialog')
  el.innerHTML=`<button class="close" aria-label="Close" data-action="close">${icon('close')}</button>
    <h2 id="dialog-title">${escapeHTML(title)}</h2>${message}${actions}`
  el.showModal()
}
function about() {
  const explanation = {
    demo: 'The six notes contain real excerpts from public GitHub releases. We reveal an existing HTTPX line as a simulated revision. The timing is fictional. All interactions work offline. Source links open GitHub or PyPI. The Sprite run page contains a separate captured check.',
    public: 'This session uses anonymous read-only GitHub requests for a fixed catalog of public repositories. The Sprite gateway is not involved.',
    sprite: 'This session checked public releases through the pinned Sprites 2 GitHub connector. Patchmas never handles the account token.'
  }[data.mode]
  dialog(sourceLabel[data.mode],`<p>${explanation}</p>
      <h3>What the agent checks</h3><p>Red flags a security cue, an explicit compatibility warning or an edit. Amber highlights watched terms, sparse notes and file requirements. Python means your saved interpreter falls below the archived file minimum. A quiet patch means no rule fired. Check complex requirements manually.</p>
      <p>Every patch stands for one release. A new note fingerprint can reopen a reviewed tag. This fixed-rule assistant cannot determine whether an upgrade is safe.</p>
      <h3>Scope</h3><p>Live checks keep the two most recent supported stable tags among the first ten releases per repository. The interactive inbox checks on request. A separate watch command supports a limited number of scheduled checks. The local archive keeps at most 36 distinct snapshots across selected projects. No packages are installed or modified.</p>`)
}

async function read() {
  const r=await fetch('/api/state',{cache:'no-store'})
  if(!r.ok) throw new Error('Could not load the local archive.')
  data=loadReport(await r.json())
  render()
}
async function act(action,payload) {
  if(busy) return
  busy=true
  document.body.setAttribute('aria-busy','true')
  if(data.mode!=='demo' && (action==='scan'||action==='settings')) notice('Checking your selection…',true)
  try {
    const response=await fetch('/api/action',{method:'POST',headers:{
      'Content-Type':'application/json','X-Patchmas':data.guard
    },body:JSON.stringify({action,revision:data.revision,data:payload})})
    const updated=await response.json()
    if(!response.ok) {
      if(response.status===409 || response.status===403) await read()
      throw new Error(updated.error)
    }
    data=loadReport(updated)
    const found=data.items.find(i=>i.key===payload)
    if(action==='reveal') {
      state.tab='review'
      const changed=data.items.find(i=>i.diff)
      enter('detail',changed.key)
      notice(changed.reopened?'HTTPX changed. Your decision was reopened.':'HTTPX changed under the same tag.')
    } else if (action==='review'||action==='undo') {
      if(action==='undo' && state.tab==='done') state.tab='all'
      if(action==='review'&&data.mode==='demo'&&payload==='encode/httpx@0.29.0'&&!data.revealed)state.tab='review'
      enter()
      notice(action==='review'?`${found.name} ${found.tag} reviewed. Undo from Reviewed.`:'Review undone.')
    } else {
      state.tab='review'
      enter()
      notice(action==='reset'?'Replay reset.':action==='settings'?'Stack saved. Notes reassessed.':'Check complete.')
    }
  } catch(error) {
    notice(error instanceof TypeError?'Local service unavailable. Restart Patchmas to continue.':error.message)
  } finally {
    busy=false
    document.body.removeAttribute('aria-busy')
  }
}

document.addEventListener('click',event=>{
  const el=event.target.closest('[data-action]')
  if(!el||!data||busy) return
  const {action,key,tab}=el.dataset
  if(action==='lights') {
    state.lights=!state.lights
    $('.chart').classList.toggle('lit',state.lights)
    el.setAttribute('aria-pressed',String(state.lights))
    chartRedraw()
  }else if(action==='preview'){
    state.origin=state.page==='detail'?state.selected:null
    state.trial=suggestRuntime()
    enter('compare')
  }else if(action==='end-preview'){
    enter(state.origin?'detail':'inbox',state.origin)
  }else if(action==='tab') {
    state.tab=tab
    render()
    $(`[data-tab="${tab}"]`)?.focus({preventScroll:true})
  }else if(action==='detail') {
    enter('detail',key,data.events[el.dataset.event]||null)
  }else if(action==='about') about()
  else if(action==='close') $('#dialog').close()
  else if(action==='reset') dialog('Restart this replay?',
    '<p>This clears the local replay decisions, settings and activity. Other source modes keep their own archives.</p>',
    '<div class="buttons"><button class="minor" data-action="close">Cancel</button><button class="action" data-action="confirm-reset">Restart replay</button></div>')
  else if(action==='confirm-reset') {$('#dialog').close();act('reset')}
  else if(action==='back') enter()
  else if(['activity','stack','inbox'].includes(action)) {
    if(action==='inbox') state.tab='review'
    enter(action)
  }else if(['review','undo','reveal','scan'].includes(action)) act(action,key)
})

document.addEventListener('change',e=>{
  if(e.target.id!=='trialVersion'||busy||!data.options.pythons.includes(e.target.value)) return
  state.trial=e.target.value
  render()
  $('#trialVersion').focus({preventScroll:true})
})
document.addEventListener('submit',event=>{
  if(event.target.id!=='preferences') return
  event.preventDefault()
  const form = new FormData(event.target)
  const repos=data.mode==='demo'?data.prefs.repos:form.getAll('repos')
  if(!repos.length || repos.length>3) return notice('Choose one, two or three projects.')
  act('settings',{runtime:form.get('runtime'),topics:form.getAll('topics'),repos})
})
document.addEventListener('keydown',e=>{
  if(e.key==='Escape' && !$('#dialog').open) {
    if(state.page==='detail') enter()
    else if(state.page==='compare') enter(state.origin?'detail':'inbox',state.origin)
  }
})
read().catch(()=>notice('Patchmas could not load. Restart the local service.',true))
