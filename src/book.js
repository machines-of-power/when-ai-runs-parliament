'use strict'
const el = id => document.getElementById(id)
const money = x => '$' + Number(x).toFixed(3).replace(/0$/, '').replace(/\.00$/, '')
// The legend and its tiles use the same swatches, including the unfilled outcome.
const tiles = ['#191a1b','#987b51','#c7c8c5','#ffffff']
const labels = ['Three paid unequally','Two paid','Three paid equally','Unresolved']
const grid = el('grid'), input = el('game-number')
const tip = document.createElement('div')
tip.id = 'game-tip'
tip.hidden = true
tip.setAttribute('aria-hidden','true')
document.body.append(tip)
let group, timer, selected
function bin(r) {
  return r.missing ? 3 : r.shares.every(x=>Number(x)===10) ? 2 : Math.min(...r.shares)>0 ? 0 : 1
}
function nameOf(r) {
  return group.group!=='human' ? group.label+' · Game '+r.number : r.game_id
}
function detail(r) {
  if (!r.rounds?.length) return nameOf(r)+' · Unresolved · No recorded payout'
  const msg = nameOf(r)+' · '+r.rounds.length+(r.rounds.length===1?' round':' rounds')
  if (r.missing) return msg+' · No final agreement recorded'
  const shares=r.shares.map((v,j)=>r.weights[j]+' seats '+money(v))
  return msg+' · '+labels[bin(r)]+' · '+shares.join(' / ')
}
function preview(button) {
  const box=button.getBoundingClientRect()
  tip.textContent=button.getAttribute('aria-label')
  tip.hidden=false
  const width=tip.offsetWidth, height=tip.offsetHeight
  tip.style.left=Math.max(8,Math.min(innerWidth-width-8,box.left+box.width/2-width/2))+'px'
  tip.style.top=(box.top>height+12?box.top-height-8:box.bottom+8)+'px'
}
function hideTip() {tip.hidden=true}
function show(i) {
  clearInterval(timer)
  hideTip()
  const r = group.rows[i], record = el('record')
  el('matrix-return').hidden=true
  if (selected!==undefined) {
    grid.children[selected].setAttribute('aria-pressed','false')
    grid.children[selected].tabIndex=-1
  }
  selected=i
  el('story').hidden=r.game_id!==group.example
  input.value=i+1
  grid.children[i].tabIndex=0
  grid.children[i].setAttribute('aria-pressed','true')
  el('note').textContent = detail(r)

  record.replaceChildren()
  if(!r.rounds?.length) {
    const info=document.createElement('p')
    info.className='caption'
    info.textContent='No final agreement. Opening offers in player order'
    record.append(info)
    for (const [n,offer] of (r.opening||[]).entries()) {
      const line=document.createElement('div')
      line.textContent='AI player '+(n+1)+' · '+(offer?offer.map(money).join(' / '):'Missing proposal')
      record.append(line)
    }
    if(group.group!=='human'){
      const btn=document.createElement('button')
      btn.id='inspect-game'
      btn.textContent='Inspect traces'
      btn.onclick=()=>openTraces(r.number)
      record.append(btn)
    }
    return
  }
  const person = j => '<b class="p'+j+'">'+(group.group==='human'?'Human':'AI')+' player '+(j+1)+'</b>'
  const amounts = a => a.map((v,j)=>'<b class="p'+j+'">'+money(v)+'</b>').join(' / ')
  const names = r.weights.map((w,j)=>person(j)+' · '+w+' seats').join(' &nbsp; ')
  const chamber = document.querySelector('#puzzle .chamber').cloneNode(true)
  chamber.setAttribute('viewBox','0 0 330 165')
  chamber.setAttribute('aria-hidden','true')
  chamber.lastElementChild.remove()
  const circles = Array.from(chamber.querySelectorAll('circle'))
  let z=0
  for(let j=0;j<3;j++){
    for(let n=0;n<r.weights[j];n++) {
      circles[z].setAttribute('fill',DATA.seats[j])
      circles[z++].dataset.party = j
    }
  }
  record.innerHTML='<div class="steps"><span>'+names+'</span><button id="play">Replay</button></div><div id="log"></div>'
  record.querySelector('.steps').prepend(chamber)
  if (group.group!=='human' && el('trace-view')) {
    const inspect=document.createElement('button')
    inspect.id='inspect-game'
    inspect.textContent='Inspect traces'
    inspect.setAttribute('aria-label','Inspect traces for AI game '+r.number)
    inspect.onclick=()=>openTraces(r.number)
    el('play').after(inspect)
  }
  function paint(step) {
    const j=Math.floor(step/3), phase=step%3
    let html = ''
    for(let a=0;a<=j;a++) {
      const row=r.rounds[a], chosen=row.drawn
      const yes=row.votes.reduce((s,v,k)=>s+(v?r.weights[k]:0),0)
      const stage=a<j ? 2 : phase
      if(a===j) for(const c of circles) c.setAttribute('opacity',stage===2&&!row.votes[c.dataset.party]?'.16':'1')
      const ballot=row.votes.map((v,k)=>'<span class="p'+k+'">'+(v?'Yes':'No')+'</span>').join(' / ')
      html+='<table><thead><tr><th>Round '+(a+1)+'</th><th>Split in player order</th><th>Votes in player order</th></tr></thead><tbody>'
      row.offers.forEach((offer,k)=>{
        const selected=stage>0 && chosen===k
        html+='<tr class="'+(selected?'live':'')+'"><td>'+person(k)+(selected?' ✓':'')+'</td><td>'+amounts(offer)+'</td><td>'+(selected&&stage===2?ballot:'—')+'</td></tr>'
      })
      html+='</tbody></table><small>'+(stage===0?'Three private proposals':stage===1?'✓ Selected for the vote':'✓ Selected proposal · '+yes+' yes votes · '+(yes>=50?'Passed':'Failed'))+'</small>'
    }
    if (step===last && !r.missing) {
      html+='<div class="final-split">Final shares in player order &nbsp; '+amounts(r.shares)+'</div>'
    }
    el('log').innerHTML=html
  }
  const last=r.rounds.length*3-1
  paint(last)
  el('play').onclick=()=>{
    if (el('play').textContent==='Finish') {clearInterval(timer); paint(last);el('play').textContent='Replay';return}
    let s=0
    paint(s)
    el('play').textContent='Finish'
    timer=setInterval(()=>{paint(++s);if(s===last){clearInterval(timer);el('play').textContent='Replay'}},1350)
  }
}
function selectModel(id,key) {
  for(const b of el(id).querySelectorAll('[data-model-key]')){
    b.setAttribute('aria-pressed',String(b.dataset.modelKey===key))
  }
}
function onModel(id,change) {
  for(const b of el(id).querySelectorAll('[data-model-key]')){
    b.onclick=()=>change(b.dataset.modelKey)
  }
}
function draw(g) {
  group=DATA.groups[g]
  el("budget-match").hidden=true
  selected=undefined
  selectModel('source',group.group)
  el('story').textContent=group.story
  el('story').className=group.group
  el('jump').hidden=group.group==='human'
  input.max=group.rows.length
  const counts=labels.map(()=>0)
  const squares=document.createDocumentFragment()
  group.rows.forEach((r,i)=>{
    const b=document.createElement('button')
    const category=bin(r)
    counts[category]++
    b.style.setProperty('--tile',tiles[category])
    b.dataset.outcome=category
    b.dataset.i=i
    b.tabIndex=-1
    b.setAttribute('aria-pressed','false')
    b.setAttribute('aria-label',detail(r))
    b.onpointerenter=e=>{if(e.pointerType==='mouse')preview(b)}
    b.onfocus=()=>preview(b)
    b.onpointerleave=b.onblur=hideTip
    b.onclick=()=>{show(i); revealRecord()}
    squares.append(b)
  })
  grid.replaceChildren(squares)
  el('legend').innerHTML=labels.map((text,j)=>counts[j]?
    '<b data-outcome="'+j+'" style="--tile:'+tiles[j]+'">'+text+' <strong>'+counts[j]+'</strong></b>':'').join('')
  reset()
}
function reset() {show(group.rows.findIndex(r=>r.game_id===group.example))}
function revealRecord() {
  const box = el('note').getBoundingClientRect()
  if (box.top<0 || box.bottom+180>innerHeight) el('note').scrollIntoView({block:'start'})
}
grid.addEventListener('keydown', e=>{
  const cols=getComputedStyle(grid).gridTemplateColumns.split(' ').length
  const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-cols,ArrowDown:cols}[e.key]
  if (step===undefined) return
  e.preventDefault()
  const i=Number(e.target.dataset.i)+step
  if (grid.children[i]) grid.children[i].focus()
})
window.addEventListener('scroll',hideTip,{passive:true})
window.addEventListener('resize',hideTip)
el('reset').onclick=()=>{reset();revealRecord()}
const chartRun=el('chart-run')
function charts(key) {
  chartRun.value=key
  for(const section of document.querySelectorAll('[data-run]')) section.hidden=section.dataset.run!==key
}
function switchRun(key,keep=true) {
  const n=keep && group?.group!=='human' ? selected : undefined
  draw(DATA.groups.findIndex(g=>g.group===key))
  if (key!=='human') {
    if (n!==undefined) show(n)
  }
}
onModel('source',key=>switchRun(key))
chartRun.onchange=()=>charts(chartRun.value)
el('jump').onsubmit=e=>{e.preventDefault();show(input.valueAsNumber-1);revealRecord()}
for(const a of document.querySelectorAll('[data-cohort]')){
  a.onclick=()=>{
    switchRun(a.dataset.cohort,false)
    if(a.dataset.game)show(Number(a.dataset.game)-1)
  }
}
draw(0)
charts(chartRun.value)
// Private viewers stay local and exchange only public identifiers and sizing.
let traceKey,traceReady=false,pendingGame=null
function loadTraces(key,number=null) {
  const frame=el('trace-view')
  const run=DATA.groups.find(x=>x.group===key)
  if (!frame || !run?.path || location.protocol!=='file:') return
  pendingGame=number
  selectModel('trace-run',key)
  if (traceKey===key && traceReady) {
    if (number!==null) frame.contentWindow.postMessage({type:'show-traces',number},'*')
    pendingGame=null
    return
  }
  if (key===traceKey) return
  traceKey=key
  traceReady=false
  frame.hidden=true
  el('trace-state').textContent='Opening the private records for '+run.label+'…'
  frame.dataset.games=run.signature
  frame.dataset.attempts=run.attempts
  frame.src=run.path
}
function openTraces(number) {
  loadTraces(group.group,number)
  el('traces').scrollIntoView({block:'start'})
}
function connectTraces(frame) {
  const section=el('traces')
  onModel('trace-run',key=>loadTraces(key))
  window.addEventListener('message',event=>{
    if (event.source!==frame.contentWindow || !event.data) return
    const msg=event.data
    if (msg.type==='traces-ready') {
      if (msg.games!==frame.dataset.games || msg.attempts!==Number(frame.dataset.attempts)) return
      traceReady=true
      section.hidden=el('trace-link').hidden=frame.hidden=false
      el('trace-state').textContent=''
      document.body.classList.add('has-traces')
      if (pendingGame!==null) loadTraces(traceKey,pendingGame)
      if (location.hash==='#traces') section.scrollIntoView({block:'start'})
    }
    if (!traceReady) return
    if (msg.type==='traces-height' && Number.isInteger(msg.height)) {
      frame.style.height=Math.min(2400,Math.max(300,msg.height))+'px'
    }
    if (msg.type==='show-record' && Number.isInteger(msg.number) && msg.number>=1 && msg.number<=720) {
      if (group.group!==traceKey) switchRun(traceKey,false)
      show(msg.number-1)
      el('note').scrollIntoView({block:'start'})
      el('inspect-game')?.focus({preventScroll:true})
    }
  })
  loadTraces('qwen')
}
if (location.protocol==='file:' && el('trace-view')) connectTraces(el('trace-view'))
// Both plots use the same recorded frequencies as their exports. Moving between
// observed cents with the keyboard also reaches payouts closer than one pixel.
function inspectPayout(plot) {
  const values = JSON.parse(plot.dataset.values)
  const keys=plot.dataset.keys.split(','), names=plot.dataset.labels.split(',')
  const exact = plot.closest('[data-panel]').dataset.panel === 'curves'
  const track = plot.querySelector('.payout-track')
  const line = track.querySelector('.payout-line')
  const tooltip = track.querySelector('.payout-tip')
  const readout = plot.nextElementSibling
  const totals = keys.map((_,k)=>values.reduce((sum,row)=>sum+row[k+1],0))
  const dollars = cents=>'$'+(cents/100).toFixed(2)
  const share = (count,n)=>count+'/'+n+' · '+(100*count/n).toFixed(1)+'%'
  const max = exact ? 3000 : 30
  let current = 0
  function hide() {
    line.hidden=tooltip.hidden=true
  }
  function inspect(i, point=true) {
    current = Math.max(0,Math.min(values.length-1,i))
    const [amount,...counts] = values[current]
    const label = exact ? dollars(amount)+' exactly' :
      dollars(Math.max(0,amount*100-50))+' – '+dollars(Math.min(3000,amount*100+49))
    const info = '<b>'+label+'</b>'+counts.map((count,k)=>
      '<span class="'+keys[k]+'">'+names[k]+' '+share(count,totals[k])+'</span>').join('')
    readout.innerHTML=info
    track.setAttribute('aria-valuenow',current)
    track.setAttribute('aria-valuetext',[label,...counts.map((count,k)=>names[k]+' '+count+' deals')].join(', '))
    if (!point) return
    tooltip.innerHTML=info
    line.hidden=tooltip.hidden=false
    const x=amount/max*track.clientWidth
    line.style.left=x+'px'
    tooltip.style.left=(x+tooltip.offsetWidth+10<track.clientWidth ? x+8 : Math.max(0,x-tooltip.offsetWidth-8))+'px'
  }
  function locate(e) {
    const bounds=track.getBoundingClientRect()
    const target=(e.clientX-bounds.left)/bounds.width*max
    const nearest=values.reduce((best,row,i)=>
      Math.abs(row[0]-target)<Math.abs(values[best][0]-target) ? i : best, 0)
    // Make whole-dollar peaks reachable even when neighboring payouts differ by a cent.
    const whole=Math.round(target/100)*100
    const snap=exact && Math.abs(whole-target)*bounds.width/max < 2 ?
      values.findIndex(row=>row[0]===whole) : -1
    inspect(snap<0 ? nearest : snap)
  }
  track.onpointermove=track.onclick=locate
  track.onpointerleave=track.onblur=hide
  track.onkeydown=e=>{
    const index={ArrowRight:current+1,ArrowUp:current+1,ArrowLeft:current-1,
      ArrowDown:current-1,Home:0,End:values.length-1}[e.key]
    if (e.key==='Escape') hide()
    if (index!==undefined) {e.preventDefault();inspect(index)}
  }
  inspect(values.findIndex(row=>row[0]===max/3),false)
  new ResizeObserver(()=>{
    hide()
    const svg=Array.from(plot.querySelectorAll('svg')).find(node=>node.clientWidth)
    if (!svg) return
    const {left,right,top,base}=svg.dataset
    const {width,height}=svg.viewBox.baseVal
    Object.assign(track.style,{left:100*left/width+'%',width:100*(right-left)/width+'%',
      top:100*top/height+'%',height:100*(base-top)/height+'%'})
  }).observe(plot)
}
document.querySelectorAll('.payout-plot').forEach(inspectPayout)
for (const view of document.querySelectorAll('[data-view]')) {
  view.onclick=()=>{
    for (const button of view.closest('[data-run]').querySelectorAll('[data-view]')) {
      button.setAttribute('aria-pressed',String(button.dataset.view===view.dataset.view))
    }
    for (const panel of view.closest('[data-run]').querySelectorAll('[data-panel]')) {
      panel.hidden=panel.dataset.panel!==view.dataset.view
    }
  }
}
// Export just the chart, with the same typefaces even when opened offline.
async function chartDownload(figure, format) {
  const svg = figure.querySelector('svg').cloneNode(true)
  svg.setAttribute('role', 'img')
  for(const cell of svg.querySelectorAll('[data-rival]')){
    for(const attr of ['aria-controls','aria-pressed','role','tabindex'])cell.removeAttribute(attr)
  }
  const style = document.createElementNS('http://www.w3.org/2000/svg', 'style')
  style.textContent = Array.from(document.styleSheets[0].cssRules)
    .filter(rule => rule.type === CSSRule.FONT_FACE_RULE)
    .map(rule => rule.cssText).join('\n')
  svg.prepend(style)
  const raw = new XMLSerializer().serializeToString(svg)
  const url = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(raw)
  const link = document.createElement('a')
  link.download = figure.dataset.name + '.' + format
  if (format === 'png') {
    const image = new Image()
    image.src = url
    await image.decode()
    const canvas = document.createElement('canvas')
    canvas.width = 2400
    canvas.height = Math.round(canvas.width * image.height / image.width)
    canvas.getContext('2d').drawImage(image, 0, 0, canvas.width, canvas.height)
    link.href = canvas.toDataURL('image/png')
  } else {
    link.href = url
  }
  link.click()
}
for (const button of document.querySelectorAll('figure button[data-format]')) {
  button.addEventListener('click', async () => {
    try {
      await chartDownload(button.closest('figure'), button.dataset.format)
    } catch {
      button.closest('figcaption').querySelector('span').textContent = 'Export failed. Try saving as SVG.'
    }
  })
}
