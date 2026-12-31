'use strict'
const byId = id => document.getElementById(id)
const {games, prompts} = JSON.parse(byId('records').textContent)
byId('records').remove()
const search = byId('q'), list = byId('list'), panel = byId('game')
const picker = byId('trace'), reader = byId('text')
const filters = ['role','kind','attempt','payout','number','sort'].map(byId)
const narrow = matchMedia('(max-width: 760px)')
const embedded = parent!==window && location.hash==='#notebook'
if (embedded) document.body.classList.add('embedded')
const money = cents => '$'+(Math.round(cents)/100).toFixed(2)
const plural = (n,word) => n.toLocaleString('en-US')+' '+word+(n===1?'':word==='match'?'es':'s')
const split = shares => shares.map(x=>money(Number(x)*100)).join(' / ')
const kindOf = trace => trace.kind==='vote'?'Vote':'Proposal'
const roleOf = (g,t) => 'AI player '+(t.player+1)+' · '+g.weights[t.player]+' seats'
const text = (id,value) => {byId(id).textContent=value}
const node = (tag,value,cls='') => {
  const el = document.createElement(tag)
  el.textContent=value
  if (cls) el.className=cls
  return el
}
for (const g of games) {
  g.small=g.weights.indexOf(9)
  g.roundCount=g.traces.reduce((n,t)=>Math.max(n,t.round),g.rounds.length)
  if (!g.shares) {g.cents=null;g.band="missing";continue}
  g.paidAll=Math.min(...g.shares)>0
  g.even=g.shares.every(x=>Number(x)===10)
  g.cents=Math.round(Number(g.shares[g.small])*100)
  g.band=g.cents===0?'none':g.cents<1000?'low':g.cents===1000?'equal':'high'
}
byId('number').max=Math.max(...games.map(g=>g.number))

// Literal search in the saved reasoning field only. Keep the original text for display.
function pattern() {
  const term=search.value.trim()
  if (!term) return null
  const literal=term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s+')
  const boundary='[\\p{L}\\p{N}_]'
  return new RegExp(byId('whole').checked?'(?<!'+boundary+')'+literal+'(?!'+boundary+')':literal,'iu')
}
function highlight(el,source,regex) {
  if (!regex) {el.textContent=source;return}
  const parts=document.createDocumentFragment()
  let index=0
  for (const match of source.matchAll(new RegExp(regex.source,'giu'))) {
    parts.append(source.slice(index,match.index),node('mark',match[0]))
    index=match.index+match[0].length
  }
  parts.append(source.slice(index))
  el.replaceChildren(parts)
}
let matches=[],selected=-1,active=-1,matcher=null
function searchGames() {
  const [role,kind,attempt,payout,number,sort]=filters.map(e=>e.value)
  matcher=pattern()
  matches=[]
  for (const g of games) {
    if ((number && g.number!==Number(number)) || (payout && payout!==g.band && !(payout==='even' && g.even) && !(payout==='three' && g.paidAll) && !(payout==='two' && g.shares && !g.paidAll))) continue
    const hits=[]
    g.traces.forEach((t,i)=>{
      if (role && Number(role)!==g.weights[t.player] && Number(role)!==t.player+1) return
      if (kind && t.kind!==kind) return
      if (attempt && (attempt==='discarded')!==Boolean(t.error)) return
      if (!matcher || matcher.test(t.reasoning||'')) hits.push(i)
    })
    if (hits.length) matches.push({game:g,hits})
  }
  if (sort==='low' || sort==='high') matches.sort((a,b)=>{
    const x=a.game.cents,y=b.game.cents
    if (x===null || y===null) return Number(x===null)-Number(y===null)
    return sort==='low'?x-y:y-x
  })
  if (sort==='hits') matches.sort((a,b)=>b.hits.length-a.hits.length)
  const n=matches.length
  if (embedded) list.closest('.workspace').classList.toggle('single',Boolean(number) && n===1)
  const paid=matches.filter(m=>m.game.cents!==null).length
  const small=matches.reduce((sum,m)=>sum+m.game.cents,0)
  const count=matches.reduce((sum,m)=>sum+m.hits.length,0)
  text('gameCount',plural(n,'game'))
  text('traceCount',plural(count,'trace'))
  text('allPaid',matches.filter(m=>m.game.paidAll).length+' / '+paid)
  text('mean9',paid?money(small/paid):'—')
  text('mean45',paid?money((3000*paid-small)/(2*paid)):'—')
  const fragment=document.createDocumentFragment()
  matches.forEach(({game:g,hits},i)=>{
    const first=g.traces[hits[0]]
    const b=node('button','')
    b.dataset.index=i
    b.tabIndex=-1
    b.setAttribute('aria-pressed','false')
    const head=node('span','','row')
    const pay=node('b',g.cents===null?'Unresolved':g.even?'Equal split':g.paidAll?'Three paid':'Two paid','smallmoney')
    head.append(node('strong','Game '+g.number),pay)
    const detail=matcher?roleOf(g,first)+' · '+kindOf(first):plural(g.roundCount,'round')
    b.append(head,node('small',plural(hits.length,'trace')+' · '+detail))
    if (matcher) {
      const s=first.reasoning
      const hit=matcher.exec(s)
      const start=Math.max(0,hit.index-35),end=hit.index+hit[0].length+88
      const snippet=node('span','','excerpt')
      highlight(snippet,(start?'…':'')+s.slice(start,end)+(end<s.length?'…':''),matcher)
      b.append(snippet)
    }
    fragment.append(b)
  })
  if (!n) fragment.append(node('p','No games match. Try another phrase or reset the filters.','empty'))
  list.replaceChildren(fragment)
  list.scrollTop=0
  selected=-1
  panel.hidden=!n
  if (n) selectGame(0)
  else {reader.replaceChildren();picker.replaceChildren()}
}

function showPayouts(g) {
  const table=byId('split')
  const head=table.createTHead(),body=table.createTBody()
  const seats=head.insertRow(),shares=body.insertRow(),payments=body.insertRow()
  seats.append(node('th','Final split'))
  shares.append(node('th','From $30'))
  payments.append(node('th','With $8 fee'))
  g.weights.forEach((w,i)=>{
    const label=node('th','AI player '+(i+1)+' ','p'+i)
    label.append(node('small',w+' seats'))
    const share=node('td','$'+g.shares[i]),paid=node('td','$'+g.payments[i])
    if (i===g.small) [label,share,paid].forEach(el=>el.classList.add('minor'))
    seats.append(label)
    shares.append(share)
    payments.append(paid)
  })
}
function selectGame(i,fromList=false) {
  if (!matches[i]) return
  const old=list.children[selected]
  if (old) {old.setAttribute('aria-pressed','false');old.tabIndex=-1}
  selected=i
  const btn=list.children[i]
  btn.setAttribute('aria-pressed','true')
  btn.tabIndex=0
  const rect=btn.getBoundingClientRect(),frame=list.getBoundingClientRect()
  if (rect.top<frame.top) list.scrollTop+=rect.top-frame.top
  if (rect.bottom>frame.bottom) list.scrollTop+=rect.bottom-frame.bottom
  const {game:g,hits}=matches[i]
  text('heading','Game '+g.number)
  if (embedded) {
    const link=node('button','Game '+g.number)
    link.title='Show this game in the notebook grid'
    link.setAttribute('aria-label','Show game '+g.number+' in the notebook grid')
    link.onclick=()=>parent.postMessage({type:'show-record',number:g.number},'*')
    byId('heading').replaceChildren(link)
  }
  text('length',plural(g.roundCount,'round'))
  byId('prev').disabled=i===0
  byId('next').disabled=i===matches.length-1
  byId('split').replaceChildren()
  if (g.shares) showPayouts(g)
  picker.replaceChildren()
  g.traces.forEach((t,index)=>{
    const flag=t.error?' · discarded':t.attempt>1?' · retry '+t.attempt:''
    const label='Round '+t.round+' · AI player '+(t.player+1)+' · '+kindOf(t)+flag
    const selected=hits.includes(index)
    picker.add(new Option((selected && hits.length!==g.traces.length?'Match · ':'')+label,index))
  })
  openTrace(hits[0])
  if (fromList && narrow.matches) panel.scrollIntoView({block:'start'})
}

function openTrace(index) {
  active=index
  const {game:g,hits}=matches[selected]
  const t=g.traces[index],round=g.rounds[t.round-1]
  picker.value=String(index)
  const at=hits.indexOf(index)
  text('position',at<0?'Outside filter':(at+1)+' of '+plural(hits.length,'match'))
  byId('earlier').disabled=at===0
  byId('later').disabled=at===hits.length-1
  const box=byId('choice')
  box.replaceChildren()
  box.style.borderLeftColor=['var(--ink-mark)','var(--umber)','var(--graphite)'][t.player]
  if (!round) {box.append(node('p','No final agreement recorded. This game is excluded from the averages.','warning'));display('reasoning');return}
  if (t.error) box.append(node('p','Attempt '+t.attempt+' discarded · '+t.error,'warning'))
  else if (t.kind==='proposal') {
    const status=t.player===round.drawn?'Drawn for a vote':'Not drawn'
    box.append(node('p','Proposed for players 1 / 2 / 3 · '+split(round.offers[t.player])+' · '+status))
  } else {
    box.append(node('p','Voted '+(round.votes[t.player]?'yes':'no')+' on an offer of $'+round.offers[round.drawn][t.player]))
  }
  const yes=round.votes.reduce((n,v,i)=>n+(v?g.weights[i]:0),0)
  const result=yes>=50?'passed':'failed'
  box.append(node('p','AI player '+(round.drawn+1)+'’s split · '+split(round.offers[round.drawn])+
    ' · '+yes+' yes votes · '+result,'muted'))
  display('reasoning')
}

function display(mode) {
  const t=matches[selected].game.traces[active]
  for(const btn of document.querySelectorAll('[data-mode]'))btn.setAttribute('aria-pressed',String(btn.dataset.mode===mode))
  const value=mode==='prompt'?prompts[t.prompt]:t[mode]
  highlight(reader,value||'[No '+(mode==='reasoning'?'trace':mode)+' recorded]',mode==='reasoning'?matcher:null)
  const notes=['Attempt '+t.attempt]
  if (mode==='reasoning' && t.thinking_tokens!=null) notes.push(t.thinking_tokens+' thinking tokens')
  if (t.truncated) notes.push('Answer truncated')
  text('status',notes.join(' · '))
  reader.scrollTop=0
  const mark=reader.querySelector('mark')
  if (mark) {
    const bounds=reader.getBoundingClientRect(),hit=mark.getBoundingClientRect()
    if (hit.bottom>bounds.bottom-24) reader.scrollTop=hit.top-bounds.top-reader.clientHeight*.4
  }
}
function stepTrace(direction) {
  const {hits}=matches[selected]
  const pos=hits.indexOf(active)
  const index=pos<0?(direction>0?0:hits.length-1):pos+direction
  if (hits[index]!==undefined) openTrace(hits[index])
}
list.onclick=e=>{
  const btn=e.target.closest('button')
  if (btn) selectGame(Number(btn.dataset.index),true)
}
list.onkeydown=e=>{
  if (!['ArrowDown','ArrowUp'].includes(e.key)) return
  e.preventDefault()
  selectGame(selected+(e.key==='ArrowDown'?1:-1))
  list.children[selected].focus({preventScroll:true})
}
byId('back').onclick=()=>list.children[selected].scrollIntoView({block:'center'})
byId('prev').onclick=()=>selectGame(selected-1)
byId('next').onclick=()=>selectGame(selected+1)
byId('earlier').onclick=()=>stepTrace(-1)
byId('later').onclick=()=>stepTrace(1)
picker.onchange=()=>openTrace(Number(picker.value))
for(const tab of document.querySelectorAll('[data-mode]')) tab.onclick=()=>display(tab.dataset.mode)
let wait
function update() {clearTimeout(wait);searchGames()}
function schedule() {clearTimeout(wait);wait=setTimeout(update,100)}
for(const field of [...filters,byId('whole')]) field.oninput=update
search.oninput=schedule
search.onkeydown=e=>{if(e.key==='Enter')update()}
for (const button of document.querySelectorAll('.examples button')) {
  button.onclick=()=>{search.value=button.textContent;update()}
}
function resetSearch(number='') {
  for (const item of filters) item.value=''
  byId('whole').checked=false
  search.value=''
  byId('number').value=number
  if (!number) search.focus({preventScroll:true})
  update()
}
byId('reset').onclick=()=>resetSearch()
update()
if (embedded) {
  byId('all-games').hidden=false
  byId('all-games').onclick=()=>{
    byId('number').value=''
    update()
    search.focus({preventScroll:true})
  }
  window.addEventListener('message',event=>{
    if (event.source!==parent || event.data?.type!=='show-traces') return
    const number=event.data.number
    if (!Number.isInteger(number) || games[number-1]?.number!==number) return
    resetSearch(number)
    const g=games[number-1]
    const first=g.traces.findIndex(t=>t.round===1 && t.kind==='proposal' &&
      t.player===g.rounds[0]?.drawn && !t.error)
    if (first!==-1) openTrace(first)
  })
  const main=document.querySelector('main')
  parent.postMessage({type:'traces-ready',
    games:document.querySelector('meta[name="game-signature"]').content,
    attempts:games.reduce((total,g)=>total+g.traces.length,0)},'*')
  new ResizeObserver(()=>{
    if (main.offsetWidth) parent.postMessage({type:'traces-height',height:main.offsetHeight},'*')
  }).observe(main)
}
