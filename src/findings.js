// Every displayed category points back to the full game in the existing replay.
const offerGrid=el('offer-grid'), filterSelect=el('offer-filter')
const cohortRows=Object.fromEntries(DATA.groups.map(g=>[g.group,g.rows]))
let mode='first', offerSource='human'
function dollars(value) {
  return '$'+Number(value).toFixed(3).replace(/0$/,'')
}
function describeOffer(key,row) {
  const game=cohortRows[key][row.game], turn=game.rounds?.[row.round-1]
  const p=row.proposer, s=game.weights.indexOf(9)
  const offer=(turn?.offers||game.opening)[p]
  const label=key==='human'?game.game_id:'Game '+game.number
  let text=label+' · Round '+row.round+' · '+(!turn?'Incomplete vote':row.passed?'Passed':'Rejected')
  text+=' · Proposed split: '+dollars(offer[p])+' for the proposer, '+dollars(offer[s])+' for 9 seats, '+dollars(offer[3-p-s])+' for the other 45 seats.'
  if (row.round>1) {
    const prior=game.rounds[row.round-2]
    text+=' Previously the 9-seat party voted '+(prior.votes[s]?'yes':'no')+' on '+dollars(prior.offers[prior.drawn][s])+'.'
  }
  return text
}
function renderOffers(){
  const key=offerSource, filter=filterSelect.value
  selectModel('offer-source',key)
  document.querySelectorAll('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.mode===mode))
  document.querySelectorAll('[data-offers]').forEach(f=>f.hidden=f.dataset.offers!==mode)
  const sample=DATA.offers[key].filter(r=>mode==='first'?r.round===1:mode==='deal'?r.passed:true)
  const rows=sample.filter(r=>filter==='all'||r.choice===Number(filter))
  el('offer-count').textContent=rows.length+' of '+sample.length+' proposals'
  el('offer-preview').textContent=rows.length?describeOffer(key,rows[0]):'No proposals in this category.'
  const squares=document.createDocumentFragment()
  let active
  rows.forEach((row,i)=>{
    const b=document.createElement('button')
    b.style.setProperty('--tile',tiles[row.choice])
    b.tabIndex=i===0?0:-1
    b.dataset.index=i
    b.setAttribute('aria-label',describeOffer(key,row))
    function display(){
      if(active){active.removeAttribute('aria-pressed');active.tabIndex=-1}
      active=b;b.tabIndex=0;b.setAttribute('aria-pressed','true')
      el('offer-preview').textContent=b.getAttribute('aria-label')
    }
    if (!i) display()
    b.onpointerenter=e=>{if(e.pointerType==='mouse')display()}
    b.onfocus=display
    b.onclick=()=>{
      switchRun(key,false)
      show(row.game)
      revealRecord()
    }
    squares.appendChild(b)
  })
  offerGrid.replaceChildren(squares)
}
offerGrid.onkeydown=e=>{
  const cols=getComputedStyle(offerGrid).gridTemplateColumns.split(' ').length
  const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-cols,ArrowDown:cols}[e.key]
  if(step){e.preventDefault();offerGrid.children[Number(e.target.dataset.index)+step]?.focus()}
}
function filterOffers(sample,choice) {
  offerSource=sample
  filterSelect.value=choice
  renderOffers()
  el('offer-browser').scrollIntoView({block:'nearest'})
}
document.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>{
  mode=b.dataset.mode;filterSelect.value='all';renderOffers()
})
onModel('offer-source',key=>{offerSource=key;renderOffers()})
filterSelect.onchange=renderOffers
el('exceptions').onclick=()=>{mode='vote';filterOffers('muse','1')}
function activate(button,fn){
  button.onclick=fn
  button.onkeydown=e=>{
    if(e.key==='Enter'||e.key===' '){e.preventDefault();fn()}
  }
}
document.querySelectorAll('[data-choice]').forEach(b=>{
  activate(b,()=>filterOffers(b.dataset.sample,b.dataset.choice))
})
renderOffers()
const gapNotes=[
  'In the symmetric model, each party has the same chance of earning $20, $10 or $0.',
  'The 27 human players reached 81 recorded agreements. Two games have no final payout.',
  'Four Qwen games ended without a valid ballot. Their offers are recorded, but their payouts are unknown.',
  'Both large parties offered money to the small party in the first round. Muse Glimmer paid the small party in 711 of 720 deals.'
]
el('gap-readout').textContent=gapNotes[0]
for(const row of document.querySelectorAll('#payout-gap [data-row]')){
  const i=Number(row.dataset.row)
  row.onfocus=row.onmouseenter=()=>{el('gap-readout').textContent=gapNotes[i]}
  activate(row,()=>{
    if(i===0){el('predictions').scrollIntoView();return}
    switchRun(['','human','qwen','muse'][i],false)
    el('records').scrollIntoView()
  })
}
for(const b of document.querySelectorAll('.trace-example')){
  b.onclick=()=>{
    switchRun(b.dataset.model,false)
    show(Number(b.dataset.number)-1)
    openTraces(Number(b.dataset.number))
  }
}

// Keep every game in its original position when highlighting a chart selection.
const matchNote=el('budget-match')
el('clear-match').onclick=()=>{
  matchNote.hidden=true
  for(const b of grid.children)b.classList.remove('dim')
}
for(const panel of document.querySelectorAll('.budget-set')){
  const buttons=panel.querySelectorAll('[data-budget-view]')
  for(const button of buttons)button.onclick=()=>{
    for(const b of buttons)b.setAttribute('aria-pressed',String(b===button))
    for(const f of panel.querySelectorAll('[data-budget-panel]'))f.hidden=f.dataset.budgetPanel!==button.dataset.budgetView
  }
  for(const row of panel.querySelectorAll('[data-budget]'))activate(row,()=>{
    const key=row.dataset.budget
    if(key==='theory'){el('predictions').scrollIntoView();return}
    switchRun(key,false)
    const view=row.closest('figure').dataset.budgetPanel
    if(view!=='means'){
      const counts=new Map()
      const splits=group.rows.map(g=>{
        if(g.missing)return null
        const amounts=g.shares.map(Number)
        const kept=amounts.splice(g.rounds.at(-1).drawn,1)[0]
        const split=[kept,...amounts.sort((a,b)=>b-a)]
        counts.set(String(split),(counts.get(String(split))||0)+1)
        return split
      })
      const common=Array.from(counts).sort((a,b)=>b[1]-a[1])[0][0]
      const matches=splits.map(x=>x && (view==='common'?String(x)===common:Math.min(...x)>=Number(view)))
      const first=matches.findIndex(Boolean)
      matches.forEach((ok,i)=>grid.children[i].classList.toggle('dim',!ok))
      if(first>=0)show(first)
      const rule=view==='common'?common.split(',').map(money).join(' / '):view==='10'?'$10 each':'at least '+money(view)+' each'
      matchNote.querySelector('span').textContent=matches.filter(Boolean).length+' agreements with '+rule+'. Other games are faded.'
      matchNote.hidden=false
    }
    el('records').scrollIntoView()
  })
}

// The four cells use the partner chart's category codes, restricted to final deals.
const payoffCells=document.querySelectorAll('#rival-payoffs [data-rival]')
const payoffDetail=el('matrix-detail')
const payoffBody=el('matrix-body')
const payoffReturn=el('matrix-return')
let selectedMatrixGame
function scrollToMatrixDetail(){
  payoffDetail.focus({preventScroll:true})
  payoffDetail.scrollIntoView({block:'nearest'})
}
for(const cell of payoffCells)activate(cell,()=>{
  const {rival:key,split}=cell.dataset
  const selection=Array.from(payoffCells).filter(c=>c.dataset.rival===key && c.dataset.split===split)
  for(const c of payoffCells)c.setAttribute('aria-pressed',String(selection.includes(c)))
  const label=cell.getAttribute('aria-label').split(' · ')
  el('matrix-label').textContent=label.slice(0,2).join(' · ')
  const deals=(DATA.offers[key]||[]).filter(r=>r.passed && r.choice===Number(split))
  el('matrix-info').textContent=key==='theory'
    ?'The symmetric model predicts '+label[3]+' for this outcome. The proposer keeps $20 and pays one rival $10. Each rival has an equal chance.'
    :label.slice(2).join(' · ')
  const rows=document.createDocumentFragment()
  for(const r of deals){
    const game=cohortRows[key][r.game], small=game.weights.indexOf(9)
    const tr=document.createElement('tr')
    const link=document.createElement('button')
    link.type='button'
    link.textContent=key==='human'?game.game_id:'Game '+game.number
    link.onclick=()=>{
      switchRun(key,false)
      show(r.game)
      selectedMatrixGame=link
      payoffReturn.hidden=false
      el('note').scrollIntoView({block:'start'})
      el('play').focus({preventScroll:true})
    }
    tr.insertCell().append(link)
    for(const j of [small,3-small-r.proposer,r.proposer])tr.insertCell().textContent=dollars(game.shares[j])
    tr.insertCell().textContent=r.round
    rows.appendChild(tr)
  }
  payoffBody.replaceChildren(rows)
  el('matrix-list').hidden=deals.length===0
  el('matrix-list').scrollTop=0
  payoffReturn.hidden=true
  payoffDetail.hidden=false
  el('matrix-close').onclick=()=>{
    payoffDetail.hidden=payoffReturn.hidden=true
    for(const c of selection)c.setAttribute('aria-pressed','false')
    const active=selection.find(c=>c.getClientRects().length)
    active?.focus({preventScroll:true})
    active?.scrollIntoView({block:'center'})
  }
  scrollToMatrixDetail()
})
payoffReturn.onclick=()=>{
  scrollToMatrixDetail()
  selectedMatrixGame?.focus({preventScroll:true})
}
payoffDetail.addEventListener('keydown',e=>{
  if(e.key==='Escape')el('matrix-close').click()
})
