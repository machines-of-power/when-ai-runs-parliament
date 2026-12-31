// Load one game at a time. Keep model text out of markup. The raw download
// preserves all fields, including seeds larger than JS safe integers.
const traceNumber=el('trace-number')
const traceRuns=DATA.groups.filter(run=>run.path)
const traceOnline='https://machines-of-power.github.io/when-ai-runs-parliament/'
const fromFile=location.protocol==='file:'
let currentTrace, traceRequest

function traceLink(run,number,which) {
  const url=new URL(fromFile ? traceOnline : location.href)
  url.searchParams.set('model',run.group)
  url.searchParams.set('game',number)
  if(which)url.searchParams.set('decision',which)
  else url.searchParams.delete('decision')
  url.hash='traces'
  return url.href
}

function readAttempt(i) {
  const {run,number,rows}=currentTrace
  const t=rows[i]
  const title='Round '+t.round+' · Player '+(t.player+1)+' · '+t.weights[t.player]+' seats'
  const action=t.kind==='vote'?'Vote':'Proposal'
  el('trace-heading').textContent=title+' · '+action+' · Attempt '+t.attempt
  el('trace-answer').textContent=t.answer||'[Empty answer]'
  el('trace-error').hidden=!t.error
  el('trace-error').textContent=t.error?'Invalid response · '+t.error:''
  for(const [id,field] of [['prompt','prompt'],['thinking','reasoning'],['rendered','rendered'],['raw','raw']]){
    const target=el('trace-'+id)
    target.textContent=t[field]||'[No text recorded]'
    target.scrollTop=target.scrollLeft=0
    target.parentElement.open=id==='thinking'
  }
  el('trace-permalink').href=traceLink(run,number,i+1)
  el('trace-options').querySelectorAll('button').forEach((b,j)=>{
    b.setAttribute('aria-pressed',String(j===i))
  })
}

function populateTraces(state,rows) {
  const {game,number,which}=state
  if(!rows.length || rows.some(r=>r.model!==game.models[0] || r.game_id!==game.game_id ||
      r.number!==number || !['proposal','vote'].includes(r.kind) || ![0,1,2].includes(r.player)))
    throw new Error('The file does not match this game.')
  rows.sort((a,b)=>a.round-b.round || (a.kind==='vote')-(b.kind==='vote') ||
    a.player-b.player || a.attempt-b.attempt)
  state.rows=rows
  const selected=which ? which-1 : Math.max(0,rows.findIndex(t=>t.round===1 && t.kind==='proposal' &&
    t.player===game.rounds?.[0]?.drawn && !t.error))
  if(!rows[selected])throw new Error('This game has no such decision. Choose the game again.')
  const nav=el('trace-options')
  nav.replaceChildren()
  let round
  for(const [i,t] of rows.entries()){
    if(t.round!==round){
      round=t.round
      const h=document.createElement('strong')
      h.textContent='Round '+round
      nav.append(h)
    }
    const b=document.createElement('button')
    const chosen=!t.error && t.kind==='proposal' && game.rounds?.[round-1]?.drawn===t.player
    const type=t.kind==='proposal'?'Proposal':'Vote'
    const answer=t.error?'Invalid · attempt '+t.attempt :
      t.kind==='proposal'?t.parsed.map(money).join(' / '):t.parsed?'Yes':'No'
    b.textContent='P'+(t.player+1)+' · '+type+(chosen?' · Selected':'')
    const value=document.createElement('span')
    value.textContent=answer+(!t.error && t.attempt>1?' · attempt '+t.attempt:'')
    b.setAttribute('aria-label','Round '+round+' · '+b.textContent+' · '+value.textContent)
    b.append(value)
    b.onclick=()=>{
      readAttempt(i)
      if(matchMedia('(max-width: 740px)').matches)el('trace-reader').scrollIntoView()
    }
    nav.append(b)
  }
  el('trace-state').textContent=rows.length+' responses · Proposal amounts are in player order.'
  el('trace-view').hidden=false
  readAttempt(selected)
  const active=nav.querySelector('[aria-pressed=true]')
  nav.scrollTop=Math.max(0,active.offsetTop-nav.offsetTop-nav.clientHeight/2)
}

async function loadTraces(key,number,which=0,file=null) {
  const run=traceRuns.find(r=>r.group===key)
  if(!run || !Number.isInteger(number) || number<1 || number>run.rows.length)return
  traceRequest?.abort()
  traceRequest=new AbortController()
  const game=run.rows[number-1]
  const state=currentTrace={run,number,game,which}
  traceNumber.value=number
  selectModel('trace-run',key)
  el('trace-prev').disabled=number===1
  el('trace-next').disabled=number===run.rows.length
  el('trace-summary').textContent=run.label+' · Game '+number+' · '+
    (game.missing?'No recorded agreement':game.rounds.length+(game.rounds.length===1?' round':' rounds')+
      ' · Final split '+game.shares.map(money).join(' / '))
  const path=run.path+String(number).padStart(3,'0')+'.jsonl.gz'
  el('trace-download').href=fromFile ? traceOnline+path : path
  el('trace-permalink').href=traceLink(run,number,which)
  el('trace-local').hidden=!fromFile
  el('trace-view').hidden=true
  el('trace-state').textContent=''
  if(fromFile && !file)return
  el('trace-state').textContent='Loading the recorded decisions…'
  try {
    let bytes
    if(file)bytes=await file.arrayBuffer()
    else {
      const response=await fetch(path,{signal:traceRequest.signal})
      if(!response.ok)throw new Error('Game file unavailable ('+response.status+').')
      bytes=await response.arrayBuffer()
    }
    // Some hosts unwrap gzip on the way to the browser.
    const data=new Uint8Array(bytes)
    let stream=new Blob([bytes]).stream()
    if(data[0]===31 && data[1]===139)stream=stream.pipeThrough(new DecompressionStream('gzip'))
    const text=await new Response(stream).text()
    if(currentTrace!==state)return
    populateTraces(state,text.trim().split(/\r?\n/).map(line=>JSON.parse(line)))
  } catch(error) {
    if(currentTrace!==state)return
    el('trace-state').textContent='Could not open this game. '+error.message+' Retry with Go or download the game file.'
  }
}

function openTraces(number) {
  loadTraces(group.group,number)
  el('traces').scrollIntoView({block:'start'})
}

document.body.classList.add('has-traces')
onModel('trace-run',key=>loadTraces(key,currentTrace.number))
el('trace-jump').onsubmit=e=>{
  e.preventDefault()
  loadTraces(currentTrace.run.group,traceNumber.valueAsNumber)
}
for(const [id,delta] of [['prev',-1],['next',1]]){
  el('trace-'+id).onclick=()=>loadTraces(currentTrace.run.group,currentTrace.number+delta)
}
el('trace-file').onchange=e=>{
  const file=e.target.files[0]
  if(file)loadTraces(currentTrace.run.group,currentTrace.number,currentTrace.which,file)
  e.target.value=''
}
el('trace-replay').onclick=()=>{
  switchRun(currentTrace.run.group,false)
  show(currentTrace.number-1)
  el('note').scrollIntoView()
}
const traceParams=new URLSearchParams(location.search)
const requestedRun=traceRuns.find(r=>r.group===traceParams.get('model')) || traceRuns[0]
const requestedNumber=Number(traceParams.get('game'))
const initialGame=Number.isInteger(requestedNumber) && requestedNumber>0 &&
  requestedNumber<=requestedRun.rows.length ? requestedNumber : 125
loadTraces(requestedRun.group,initialGame,Number(traceParams.get('decision'))||0)
