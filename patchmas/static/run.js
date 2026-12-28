import {icon} from './icons.js'
const $=s=>document.querySelector(s)
const expected='49139894dd64e720a7a63e67d30dcda5fd8565783c660f2fe86f093a933ed5a3'
const bytesToHex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('')
const names={'pallets/click':'Click','pallets/flask':'Flask','encode/httpx':'HTTPX'}
function change() {
  const history=location.hash==='#history'
  $('#history').hidden=!history
  $('#releases').hidden=history
  $('#history-tab').setAttribute('aria-pressed',String(history))
  $('#releases-tab').setAttribute('aria-pressed',String(!history))
}
function part(parent,tag,content,cls='') {
  const el=document.createElement(tag)
  el.textContent=content
  if(cls) el.className=cls
  parent.append(el)
  return el
}
function explore(note,row,i) {
  $('#inspection').textContent=names[note.repo]+' '+note.tag
  const box=$('#details')
  box.replaceChildren()
  part(box,'p',note.repo+' · Released '+note.published.slice(0,10)+' UTC','lead')
  part(box,'h3','Release note · SHA-256')
  part(box,'code',note.notes_sha256,'digest')
  part(box,'p','The captured note matches the full text fingerprint in the archive. Patchmas normalizes line breaks and trims the edges before hashing.','lead')
  const files=row.metadata.files
  part(box,'h3','Archived PyPI requirements')
  for(const file of files) {
    const line=part(box,'div','','file')
    part(line,'code',file.name)
    part(line,'b','Python '+file.requires)
  }
  const links=part(box,'div','','links')
  const noteUrl=part(links,'a','GitHub release ↗')
  noteUrl.href='https://github.com/'+note.repo+'/releases/tag/'+note.tag
  noteUrl.rel='noopener noreferrer'
  noteUrl.target='_blank'
  part(links,'a','File details ↗').href='/labels#en/'+i
  $('dialog').showModal()
}
async function load(){
  const [capture,archive]=await Promise.all(['/run.json','/api/labels'].map(url=>fetch(url,{cache:'no-store'})))
  if(!capture.ok||!archive.ok) throw Error()
  const raw=(await capture.text()).replace(/\r\n/g,'\n')
  const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(raw))
  if(bytesToHex(hash)!==expected) throw Error()
  const record=JSON.parse(raw)
  const rows=(await archive.json()).catalog.rows
  for(const note of record.releases) {
    const i=rows.findIndex(r=>r.repo===note.repo && r.tag===note.tag)
    const r=rows[i]
    if(!r||r.digest!==note.notes_sha256||r.published!==note.published||r.metadata.files.length!==2) throw Error()
    const btn=part($('#ledger'),'button','','entry')
    btn.dataset.release=note.repo+'@'+note.tag
    btn.setAttribute('aria-haspopup','dialog')
    const mark=part(btn,'span','','match')
    mark.innerHTML=icon('ok')
    const name=part(btn,'span',names[note.repo],'package')
    part(name,'code',note.tag)
    part(btn,'code',note.notes_sha256.slice(0,12),'prefix')
    btn.insertAdjacentHTML('beforeend',icon('next'))
    btn.addEventListener('click',()=>explore(note,r,i))
  }
  for(const b of document.querySelectorAll('[data-view]'))b.onclick=()=>{location.hash=b.dataset.view}
  window.addEventListener('hashchange',change)
  change()
  $('#loading').hidden=true
  $('main').hidden=$('#download').hidden=false
}
load().catch(()=>{$('#loading').textContent='Could not verify this receipt against its archive. Check the local data files and reload.'})
