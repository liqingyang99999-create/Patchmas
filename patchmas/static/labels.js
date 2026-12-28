'use strict'
// Only the built-in catalog provides visible strings, download fields and outbound URLs.
;(async function () {
  const $ = id => document.getElementById(id)
  const versions = Array.from({length:8}, (_,n)=>'3.'+(8+n))
  const arg = location.hash.slice(1).split('/')
  const packed = $('archive')
  let zh = arg[0] === 'zh' || (packed && arg[0] !== 'en')
  let selection, runtime, focus=0, example=false, imported=false, base, rows
  let phase='ready', request=0
  const tr = (en,cn) => zh ? cn : en
  const set = (id,en,cn) => { $(id).textContent = tr(en,cn) }
  const esc = value => String(value).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  const version = v => Number(v.split('.')[1])
  const key = r => r.repo+'@'+r.tag
  const paint = (name, value) => '<div class="total"><b>'+value+'</b><small>'+name+'</small></div>'
  const glyphs = [
    ['..1.1..','1.111.1','.11.11.','11.2.11','.11.11.','1.111.1','..1.1..'],
    ['...2...','..111..','.1.1.1.','1111111','.1.1.1.','..111..','...2...'],
    ['.1...1.','111.111','.11111.','..121..','.11111.','111.111','.1...1.'],
    ['...1...','..111..','..111..','.11111.','.11111.','1111111','...2...']
  ]
  function stitch(n,cream=false) {
    let s=''
    glyphs[n].forEach((row,y)=>[...row].forEach((v,x)=>{
      if(v!=='.')s+='<path transform="translate('+(x*4)+' '+(y*4)+')" d="M.3 0 2 1 3.7 0 3.6 2.4 2 3.8.4 2.4Z" fill="'+
        (v==='2'?'#dc9532':cream?'#f2e1b9':['#ae3235','#1c6b57','#a05e1d','#657169'][n])+'"/>'
    }))
    return s
  }
  const marks = glyphs.map((_,i)=>'<svg viewBox="0 0 28 28" class="stitch" aria-hidden="true">'+stitch(i)+'</svg>')
  const knit = '<svg class="loom" aria-hidden="true" viewBox="0 0 103 75"><g opacity=".7">'+
    [0,1,2].map((i)=>[1].map((j)=>'<g transform="translate('+(2+i*36)+' '+(j*36-13)+')">'+stitch((i+j)%2,true)+'</g>').join('')).join('')+'</g></svg>'
  const badge = '<svg viewBox="0 0 28 28" aria-hidden="true"><circle cx="14" cy="14" r="12" stroke="currentColor" fill="none" stroke-width="1.7"/><path d="M14 13v7m0-12v.6" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/></svg>'
  try {
    if (packed) base=JSON.parse(packed.textContent)
    else {
      const reply=await fetch('/api/labels',{cache:'no-store',credentials:'omit'})
      if(!reply.ok)throw Error()
      base=await reply.json()
    }
    rows=base.catalog.rows
    if(rows.length!==6 || !base.selection?.items?.length)throw Error()
  } catch {
    set('alert','The saved labels could not be verified. Reopen the complete local copy.','无法核实保存的版本记录。请重新打开完整本地副本。')
    return
  }
  function choose(report, index) {
    selection=report
    runtime=report.runtime
    const pos=report.items.findIndex(i=>i.index===index && index>=0)
    const first=report.items.findIndex(i=>i.index>=0)
    focus=pos>=0 ? pos : Math.max(0,first)
  }
  function reset() {
    imported=false
    example=false
    request++ // A late local read must never replace this explicit reset.
    phase='ready'
    choose(base.selection, /^[0-5]$/.test(arg[1])?Number(arg[1]):0)
  }
  function analyze(row) {
    if(!row)return {state:'hold'}
    // The Python loader permits only non-yanked simple >=3.x observations.
    const m=row.metadata, floor=m.requires.slice(2), desc=m.description_minimum
    return {state:version(runtime)<version(floor)?'below':'meets',
      floor, mismatch:!!desc && desc!==floor}
  }
  // JSON.parse checks syntax but keeps only the last value of each repeated name.
  // Scan the validated text iteratively. A quoted string followed by ':' is a key.
  // Decode each spelling to catch e.g. "mode" and "\u006dode" in the same object.
  function parseReceipt(raw) {
    const receipt=JSON.parse(raw)
    const objects=[], parts=[]
    let offset=0
    for(let i=0;i<raw.length;) {
      const token=raw[i++]
      if(token==='{')objects.push(new Set())
      else if(token==='}')objects.pop()
      else if(token==='"') {
        const start=i-1
        while(i<raw.length) {
          const c=raw[i++]
          if(c==='"')break
          if(c==='\\')i++
        }
        const end=i
        while(i<raw.length && ' \r\n\t'.includes(raw[i]))i++
        if(raw[i]!==':')continue
        const name=JSON.parse(raw.slice(start,end)), keys=objects.at(-1)
        if(keys.has(name))return {duplicate:true}
        keys.add(name)
        // A release ID must be an integer token. JSON.parse can round a decimal
        // onto a known ID. Treat only that entry as unmatched, as the CLI does.
        if(name==='rid') {
          let from=i+1
          while(from<raw.length && ' \r\n\t'.includes(raw[from]))from++
          let to=from
          while(to<raw.length && '-+0123456789.eE'.includes(raw[to]))to++
          if(/[.eE]/.test(raw.slice(from,to))) {
            parts.push(raw.slice(offset,from),'null')
            offset=to
          }
        }
      }
    }
    return {value:parts.length?JSON.parse(parts.join('')+raw.slice(offset)):receipt}
  }
  function accepted(receipt) {
    const items=receipt?.items, mode=receipt?.mode, saved=receipt?.prefs?.runtime
    if(!['demo','public','sprite'].includes(mode)||!versions.includes(saved)||
      !Array.isArray(items)||items.length<1||items.length>36||!items.every(i=>typeof i?.key==='string'))throw Error()
    const results=items.map(i=>{
      const index=rows.findIndex(r=>key(r)===i.key), r=rows[index]
      if(!r || Object.hasOwn(i,'body') || i.unavailable!==false || items.filter(x=>x.key===i.key).length!==1 ||
        !Number.isSafeInteger(i.rid) || !['repo','tag','rid','url','published'].every(k=>i[k]===r[k]) ||
        !((mode==='demo'?r.replay:[r.digest]).includes(i.digest))) return {index:-1}
      return {index}
    })
    return {mode,runtime:saved,items:results}
  }
  const modeTitle=() => example || (!imported && packed)
    ? tr('Archived public releases · No Sprite','公开发布记录存档 · 未连接 Sprite')
    : (imported?tr('Imported receipt','本地导入的回执'):tr('Local session','本地会话')) + ' · ' +
      ({demo:tr('Replay excerpts','节选回放'),public:tr('Public mode','公开模式'),sprite:tr('Sprite mode label','Sprite 模式标记')})[selection.mode]
  function states() {
    return selection.items.map(({index})=>({row:rows[index], ...analyze(rows[index])}))
  }
  function intakeText() {
    const reading=phase==='reading'
    $('intake').dataset.phase=phase
    $('intakeTitle').hidden=$('recovery').hidden=false
    set('intakeTitle',reading?'Checking the receipt…':'Receipt import failed',
      reading?'正在核对回执…':'回执导入失败')
    set('retry','Open another receipt','重新选择回执')
    set('recover',packed?'Back to the snapshot':'Restore opening view',packed?'回到原始快照':'恢复打开时的视图')
    const issue={
      size:tr('The file is empty or too large.','文件为空或超出大小限制。'),
      encoding:tr('The file is not valid UTF-8.','文件不是有效的 UTF-8 文本。'),
      duplicate:tr('A JSON object contains a repeated key.','同一 JSON 对象中存在重名字段。'),
      invalid:tr('The file could not be read as a Patchmas receipt.','无法将文件识别为 Patchmas 回执。')
    }
    $('alert').textContent=reading
      ? tr('Reading locally. No checks are available to save or print yet.','正在本机读取，暂时没有可保存或打印的检查结果。')
      : issue[phase]+tr(' No results are available. Choose a UTF-8 Patchmas JSON receipt up to 1.5 MB.',
          '本次没有检查结果。请选择不超过 1.5 MB 的 UTF-8 格式 Patchmas JSON 回执。')
  }
  function text() {
    document.documentElement.lang=zh?'zh-CN':'en'
    document.title=tr('Patchmas · Python requirements','Patchmas · Python 版本凭据')
    set('language','中文','English')
    set('upload','Open receipt','导入回执')
    set('series','Package labels','版本凭据')
    $('files').setAttribute('aria-label',tr('Open a local Patchmas JSON receipt','选择本地 Patchmas JSON 回执'))
    const blocked=phase!=='ready'
    $('app').hidden=$('app').inert=$('save').disabled=blocked
    $('intake').hidden=!blocked
    if(blocked)return intakeText()
    $('alert').textContent=''
    delete $('intake').dataset.phase
    set('title','Is my Python new enough?','Python 版本够吗？')
    set('lead','Check the files behind a release, even when the notes say very little.','发布说明没写版本限制，也可以查发行文件的最低要求。')
    set('example','Try the six examples','试用六条样例')
    set('restore',packed?'Back to the snapshot':'Restore saved view',packed?'回到原始快照':'恢复打开时的视图')
    set('save','Save checks ↓','导出检查结果 ↓')
    $('mode').textContent=modeTitle()
    $('restore').hidden=!imported&&!example
    $('example').hidden=example || (!imported&&!!packed) || !selection.items.some(i=>i.index===-1)
    set('footnote','Only the declared Python minimum is tested. Wheels, platform and dependencies still need a separate check.',
      '只比较声明的 Python 下限。发行包能否用于你的系统、依赖是否满足，仍需另查。')
    set('about','Receipts stay in memory. Matches use the declared source mode, repository, tag, ID, publication time, URL and note digest. A match cannot authenticate a receipt. Only opening a source link leaves this page.',
      '回执只在内存中读取。按所声明的来源模式、仓库、标签、发布编号、发布时间、网址和原文摘要值匹配。匹配本身无法证明回执真伪。点开外部来源时才会离开本页。')
    const a=base.catalog
    const stamp=x=>x.slice(0,10)+' '+x.slice(11,19)
    $('dates').textContent='UTC · GitHub '+stamp(a.rechecked_at)+' · PyPI '+stamp(rows[0].capture.read_utc)+' – '+rows.at(-1).capture.read_utc.slice(11,19)
    $('list').setAttribute('aria-label',tr('Release snapshots','发布版本'))
  }
  function rowLabel(r,entry,i) {
    const rank=r?Math.floor(rows.indexOf(r)/2):3
    const names={below:tr('Below '+entry.floor,'低于 '+entry.floor),meets:tr('Meets '+entry.floor,'达到 '+entry.floor),hold:tr('Hold','待复核')}
    return '<button type="button" class="choice" data-index="'+i+'" aria-pressed="'+(i===focus)+'" aria-controls="slip">'+
      marks[rank]+'<span>'+(r?esc(r.name)+'<small>'+esc(r.tag)+'</small>':tr('Entry ','第 ')+(i+1)+tr('',' 条'))+'</span>'+
      '<span class="status '+entry.state+'">'+names[entry.state]+'</span><span class="chevron" aria-hidden="true"></span></button>'
  }
  function top(title,label) {
    return '<div class="top">'+knit+'<div class="tagtop"><div><div class="cap">'+label+'</div><h2 id="selected">'+title+'</h2></div>'+
      '<button type="button" class="back">'+tr('↑ List','↑ 返回')+'</button></div></div>'
  }
  const url=(href,name)=>'<a href="'+esc(href)+'" target="_blank" rel="noreferrer noopener">'+name+' ↗</a>'
  function renderDetail(results) {
    const entry=results[focus], r=entry.row
    let html=''
    if(!r) {
      html=top(tr('Needs review','需要复核'),tr('Unmatched record','未匹配记录'))+
        '<div class="paper"><p class="finding">'+tr('The saved version, source or fingerprint does not match uniquely. Missing, unavailable and duplicate notes also stop here.','版本、来源或原文摘要未唯一匹配。记录不全、失效或重复时也会停在这里。')+
        '</p><div class="note hold">'+badge+tr('Check the source manually. No package or link from this entry is displayed.','请人工查原始来源。这里不显示这条回执里的项目名或链接。')+'</div></div>'
    } else {
      const m=r.metadata, c=r.capture, prose=m.description_minimum
      const state=entry.state, floor=entry.floor
      const desc=prose?'<b'+(entry.mismatch?' class="red"':'')+'>'+esc(prose)+'+</b>':
       '<b class="muted">'+tr('No clear line','未提取到明示句')+'</b>'
      let finding=entry.mismatch?
       '<strong>'+tr('Different minimums. ','两处下限不同。')+'</strong>'+tr('The project description says Python '+prose+'+. The release note and both files specify '+floor+'+.','项目描述写 '+prose+'+，发布说明和两个发行文件都指向 '+floor+'+。'):
       prose ? tr('The project description and the package files give the same minimum.','项目描述与文件声明的最低版本一致。'):
       tr('The description yielded no simple minimum sentence. Both files specify Python '+floor+'+.','项目描述里未提取到明确的最低版本句。两个发行文件均要求 Python '+floor+'+。')
      if(r.observed_status==='quiet' && state==='below'){
        finding='<strong>'+tr('No alert in the saved note. ','存档里的发布说明没有触发提醒。')+'</strong>'+
          tr('The Python 3.9 review was quiet, but the files require '+floor+'+.','使用 3.9 复核时没有提醒，文件却要求 '+floor+'+。')
      }
      const result=state==='below'?tr('Python '+runtime+' falls short. These files require '+floor+'+.','Python '+runtime+' 低于要求。发行文件需要 '+floor+'+。'):
        tr('Python '+runtime+' meets the stated minimum. Installation remains untested.','Python '+runtime+' 达到声明的下限，尚未验证能否安装。')
      const gh='https://github.com/'+r.repo+'/releases/tag/'+r.tag
      const py='https://pypi.org/project/'+m.package+'/'+r.tag+'/'
      const extra=r.note_floor?tr('The full release note specifies Python '+r.note_floor+'+.','完整发布说明明确要求 Python '+r.note_floor+'+。'):
       tr('The stored note did not yield a clear minimum.','存档的发布说明未提取到明确下限。')
      html=top(esc(r.name)+' <small>'+esc(r.tag)+'</small>',tr('Release '+(rows.indexOf(r)+1)+' / 6 · Public archive','公开版本档案 '+(rows.indexOf(r)+1)+' / 6'))+
        '<div class="paper"><div class="values"><div><span>'+tr('PyPI description','PyPI 项目描述')+'</span>'+desc+'</div>'+
        '<div><span>'+tr('Requires-Python','文件最低要求')+'</span><b>'+floor+'+</b></div></div>'+
        '<div class="note '+state+'">'+badge+result+'</div><p class="finding">'+finding+'</p>'+
        '<div class="fileset">'+m.files.map(f=>'<div class="sourceRow"><code>'+esc(f.name)+'</code><strong>≥ '+esc(f.requires.slice(2))+'</strong></div>').join('')+'</div>'+
        '<details><summary>'+tr('How was this checked?','这一条怎么查的？')+'</summary><p>'+extra+' '+
          tr('The original review used the full public release, even if you opened the demo. The timing of edits in the demo is simulated.',
          '这里的依据是存档的公开发布说明全文。回放只节选部分内容，修订时间为模拟。')+'</p>'+
          '<p>'+tr('PyPI release and both listed files share one constraint. None was marked as yanked at capture. We only extract a single plain “requires Python 3.x+” sentence in the project description.',
          'PyPI 的版本字段与两条文件记录一致。采集时均未标记撤回。描述只提取唯一明确写出“requires Python 3.x+”的句子。')+'</p>'+
          '<p>GitHub ID '+r.rid+' · '+esc(r.published)+'<code>SHA-256 · '+r.digest+'</code></p>'+
          '<p>PyPI JSON · '+esc(c.read_utc)+'<code>SHA-256 · '+c.sha256+'</code></p></details>'+
        '<div class="links">'+url(gh,tr('Release','发布说明'))+url(py,tr('Description','项目描述'))+url(c.url,tr('File data','文件数据'))+'</div></div>'
    }
    $('slip').innerHTML=html
  }

  function render() {
    text()
    if(phase!=='ready')return
    const all=states(), count=key=>all.filter(r=>r.state===key).length
    const trial=runtime!==selection.runtime
    $('runtime').value=runtime
    const next=trial?selection.runtime:(runtime==='3.10'?'3.9':'3.10')
    $('toggle').textContent=(trial?tr('Restore ','还原 '):tr('Try ','试试 '))+next
    $('toggle').dataset.next=next
    $('preview').textContent=tr('Preview only · Starting version ','只预览，不改偏好 · 原版本 ')+selection.runtime
    $('totals').innerHTML=paint(tr('Below minimum','低于下限'),count('below'))+
       paint(tr('Meets minimum','达到下限'),count('meets'))+paint(tr('Unmatched','未能匹配'),count('hold'))
    $('list').innerHTML=all.map((r,i)=>rowLabel(r.row,r,i)).join('')
    renderDetail(all)
  }
  $('runtime').innerHTML=versions.map(v=>'<option value="'+v+'">'+v+'</option>').join('')
  $('runtime').onchange=e=>{if(phase==='ready'){runtime=e.target.value; render()}}
  $('toggle').onclick=e=>{if(phase==='ready'){runtime=e.currentTarget.dataset.next; render()}}
  $('language').onclick=()=>{zh=!zh;render()}
  $('list').onclick=e=>{
    const b=e.target.closest('[data-index]')
    if(!b)return
    focus=Number(b.dataset.index)
    ;[...$('list').children].forEach((v,i)=>v.setAttribute('aria-pressed',String(i===focus)))
    renderDetail(states())
    if(matchMedia('(max-width:944px)').matches) {
      $('slip').focus({preventScroll:true})
      $('slip').scrollIntoView({block:'start'})
    }
  }
  $('slip').onclick=e=>{
    if(e.target.closest('.back')){
      $('list').children[focus].focus({preventScroll:true})
      $('list').scrollIntoView({block:'start'})
    }
  }
  $('example').onclick=()=>{
    if(phase!=='ready')return
    example=true;imported=false
    choose({runtime:'3.9',mode:'public',items:rows.map((r,index)=>({index}))},0)
    render()
    $('title').scrollIntoView({block:'start'})
    $('runtime').focus({preventScroll:true})
  }
  $('restore').onclick=$('recover').onclick=()=>{reset();render();$('runtime').focus()}
  $('upload').onclick=$('retry').onclick=()=>$('files').click()
  $('files').onchange=async event=>{
    const file=event.target.files?.[0]
    if(!file)return
    event.target.value=''
    const id=++request
    // Invalidate the previous report before any asynchronous read or language switch.
    phase='reading'
    selection=runtime=null
    imported=example=false
    render()
    for(const name of ['mode','preview','totals','list','slip','dates','toggle'])$(name).replaceChildren()
    $('runtime').selectedIndex=-1
    delete $('toggle').dataset.next
    function fail(reason) {
      if(id!==request)return
      phase=reason
      render()
      $('alert').focus()
    }
    if(!(file.size>0 && file.size<=1500000))return fail('size')
    try {
      const bytes=await file.arrayBuffer()
      if(id!==request)return
      let raw
      try { raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes) }
      catch { return fail('encoding') }
      const parsed=parseReceipt(raw)
      if(parsed.duplicate)return fail('duplicate')
      const result=accepted(parsed.value)
      choose(result,0)
      imported=true
      phase='ready'
      render()
    } catch {
      fail('invalid')
    }
  }
  $('save').onclick=()=>{
    if(phase!=='ready' || !selection)return
    const report={format:'patchmas-labels/v1',source:imported?'local-file':packed||example?'public-example':'current-session',
      declared_mode:selection.mode,initial:selection.runtime,preview:runtime,scope:'Requires-Python floor only. No install or validation of the receipt issuer.',
      results:states().map((r,i)=>!r.row?{line:i+1,state:'hold'}:{line:i+1,state:r.state,minimum:r.floor,
        description_minimum:r.row.metadata.description_minimum,differs:r.mismatch,release:r.row.url,
        release_date:r.row.published,metadata:r.row.capture})}
    const a=document.createElement('a')
    a.download='patchmas-labels-'+runtime+'.json'
    a.href=URL.createObjectURL(new Blob([JSON.stringify(report,null,2)+'\n'],{type:'application/json'}))
    document.body.append(a);a.click();a.remove()
    setTimeout(()=>URL.revokeObjectURL(a.href),5000)
  }
  reset()
  render()
  $('upload').disabled=$('language').disabled=false
  if(arg[1] && matchMedia('(max-width:944px)').matches && selection.items[focus].index===Number(arg[1])) {
    await document.fonts.ready
    if(phase!=='ready' || imported)return
    $('slip').focus({preventScroll:true})
    $('slip').scrollIntoView({block:'start'})
  }
})()

