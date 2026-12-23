// Pictures of the numbers, drawn as SVG at the width they have so the words stay readable on a phone.
// Amounts are exact cents everywhere else. A picture only needs to know where to put them.
// Names go into the page as they are, so escape anything a person typed first.

// $850, $4,200, $48.3K or $1.25M. compact shortens thousands too, so an axis keeps one style.
function shortMoney(cents,compact=false) {
  const n = Math.abs(Number(cents))/100, sign = cents < 0 ? '−$' : '$'
  if (n < (compact ? 1000 : 10000)) return sign+Math.round(n).toLocaleString('en-US')
  const [size,unit] = n >= 999.5e6 ? [1e9,'B'] : n >= 999500 ? [1e6,'M'] : [1000,'K']
  return sign+Number((n/size).toPrecision(3))+unit
}

// 16.7%, or −4.0% when it's below zero.
function percentOf(part,whole,digits=1) {
  const n = (Number(part)/Number(whole)*100).toFixed(digits)
  return (Number(n) < 0 ? '−' : '')+n.replace('-','')+'%'
}

// Round amounts to label an axis with, always through zero.
function axisTicks(low,high,count=4) {
  if (!low && !high) high = 40000
  const rough = (Math.max(0,high)-Math.min(0,low) || 1)/count, ten = 10**Math.floor(Math.log10(rough))
  const step = ten*[1,2,2.5,5,10].find(n => n*ten >= rough*.999999)
  const first = Math.floor(Math.min(0,low)/step), last = Math.ceil(Math.max(0,high)/step)
  return Array.from({length:last-first+1},(_,i) => (first+i)*step)
}

// A column from one height to another, rounded only at the end it reaches.
function columnPath(x,width,from,to) {
  const r = Math.min(4,width/2,Math.abs(to-from)), back = to < from ? r : -r
  return `M${x} ${from}V${to+back}Q${x} ${to} ${x+r} ${to}H${x+width-r}Q${x+width} ${to} ${x+width} ${to+back}V${from}Z`
}

// Grid lines with their amounts at the left. y turns cents into a height in the picture.
function moneyAxis(values,width,top,bottom) {
  const ticks = axisTicks(Math.min(...values),Math.max(...values)), low = ticks[0], high = ticks.at(-1)
  const names = ticks.map(t => shortMoney(t,Math.max(-low,high) >= 1e6)), left = Math.max(...names.map(n => n.length))*7+10
  const y = cents => bottom-(Number(cents)-low)/(high-low)*(bottom-top)
  return {left,y,lines:ticks.map((t,i) => `<path class="${t ? 'grid' : 'base'}" d="M${left} ${y(t)}H${width}"/><text x="${left-8}" y="${y(t)+4}" text-anchor="end">${names[i]}</text>`).join('')}
}

// Names under a chart, as many as fit. The newest always shows, or the one that stands out. The year appears where it changes.
function timeLabels(labels,at,room,y,chosen) {
  const every = Math.max(1,Math.ceil(34/room))
  let year
  return labels.map(([name,of],i) => {
    if (((chosen ?? labels.length-1)-i)%every) return ''
    const turn = of !== year
    year = of
    return `<text${i === chosen ? ' class="mark"' : ''} x="${at(i)}" y="${y}" text-anchor="middle">${name}</text>${turn ? `<text class="year" x="${at(i)}" y="${y+15}" text-anchor="middle">${of}</text>` : ''}`
  }).join('')
}

// Columns side by side for each label. series is {color,values}, and line is drawn over them on the same scale.
// chosen is the place that stands out, with the others faded.
function columnChart(width,{labels,series,line,chosen},height=250) {
  const all = [...series,...(line ? [line] : [])].flatMap(s => s.values.map(Number))
  const {left,y,lines} = moneyAxis(all,width,10,height-40), slot = (width-left)/labels.length, gap = 2
  const thick = Math.max(1.5,Math.min(24,(slot*.7-gap*(series.length-1))/series.length)), span = (thick+gap)*series.length-gap
  const middle = i => left+slot*(i+.5)
  const columns = series.map((s,k) => s.values.map((v,i) => {
    if (!v) return ''
    const d = columnPath(middle(i)-span/2+k*(thick+gap),thick,y(0),y(v))
    // White under a faded column keeps the grid from showing through it.
    return (chosen ?? i) === i ? `<path class="${s.color}" d="${d}"/>` : `<path class="under" d="${d}"/><path class="${s.color} past" d="${d}"/>`
  }).join('')).join('')
  const path = line && 'M'+line.values.map((v,i) => `${middle(i)} ${y(v)}`).join('L')
  return {height,at:labels.map((_,i) => ({x:middle(i),width:slot})),svg:lines+`<g>${columns}</g>`+
    (line ? `<path class="halo" d="${path}"/><path class="line ${line.color}" d="${path}"/>`+(slot < 16 ? '' : line.values.map((v,i) => `<circle class="dot ${line.color}" cx="${middle(i)}" cy="${y(v)}" r="4"/>`).join('')) : '')+
    timeLabels(labels,middle,slot,height-22,chosen)}
}

// One balance for each day, with the lowest and the newest marked.
function balanceChart(width,{days,values,color},height=230) {
  const amounts = values.map(Number), {left,y,lines} = moneyAxis(amounts,width,22,height-40)
  const x = i => left+(width-left-6)*(values.length > 1 ? i/(values.length-1) : 1), last = values.length-1
  const low = amounts.indexOf(Math.min(...amounts)), path = 'M'+amounts.map((v,i) => `${x(i)} ${y(v)}`).join('L')
  const weeks = days.length < 62, starts = days.flatMap((day,i) => (weeks ? (last-i)%7 === 0 : day.endsWith('-01')) && x(i) < width-14 ? [i] : [])
  const dot = i => `<circle class="dot ${color}" cx="${x(i)}" cy="${y(amounts[i])}" r="4.5"/>`
  // The line never goes below its lowest point, so there's always room beside it.
  const side = x(low) < width/2 ? 1 : -1
  // The newest amount goes over its dot, or under it when the line comes down to it.
  const newest = y(amounts[last]), falls = amounts.some((v,i) => x(i) > width-54 && y(v) < newest-6)
  return {height,at:amounts.map((v,i) => ({x:x(i),y:y(v)})),svg:lines+
    `<path class="area ${color}" d="${path}L${x(last)} ${y(0)}L${x(0)} ${y(0)}Z"/><path class="line ${color}" d="${path}"/>`+
    (low && x(last)-x(low) > 40 ? `${dot(low)}<text class="mark" x="${x(low)+side*10}" y="${y(amounts[low])+4}" text-anchor="${side > 0 ? 'start' : 'end'}">Lowest ${shortMoney(values[low])}</text>` : '')+
    `${dot(last)}<text class="mark" x="${width}" y="${newest+(falls && newest+20 <= height-40 ? 20 : -12)}" text-anchor="end">${shortMoney(values[last])}</text>`+
    timeLabels(starts.map(i => weeks ? dayLabel(days[i]).split(', ') : monthLabel(days[i])),i => x(starts[i]),(width-left)/(days.length/(weeks ? 7 : 30.4)),height-22)}
}

// Where an amount began, what moved it and where it ended. A step with a total stands on the baseline.
function stepChart(width,{steps},height=260) {
  let level = 0n
  const spans = steps.map(({value,total}) => {
    const from = total ? 0n : level
    level = total ? value : level+value
    return [from,level]
  })
  const {left,y,lines} = moneyAxis(spans.flat().map(Number),width,24,height-40), slot = (width-left)/steps.length, thick = Math.min(72,slot*.62)
  const middle = i => left+slot*(i+.5)
  return {height,at:steps.map((_,i) => ({x:middle(i),width:slot})),svg:lines+steps.map(({name,value,color,total},i) => {
    const [from,to] = spans[i].map(y), top = Math.min(from,to), end = Math.max(from,to), next = i+1 < steps.length ? `<path class="join" d="M${middle(i)+thick/2} ${to}H${middle(i+1)-thick/2}"/>` : ''
    // The amount of a fall goes under it, clear of the rise before it, unless that would reach the names.
    const under = !total && value < 0n && end+20 < height-40
    return next+(value || total ? `<path class="${color}" d="${columnPath(middle(i)-thick/2,thick,from,to)}"/>` : '')+
      `<text class="mark" x="${middle(i)}" y="${under ? end+17 : top-8}" text-anchor="middle">${total || value <= 0n ? '' : '+'}${shortMoney(value)}</text><text x="${middle(i)}" y="${height-22+(slot < 66 && i%2 ? 15 : 0)}" text-anchor="middle">${name}</text>`
  }).join('')}
}

// Bars on one scale, each split into parts with its share printed where it fits.
function shareChart(width,bars,whole) {
  const size = 34, step = size+34
  return {height:step*bars.length-10,at:[],svg:bars.map(({name,parts},k) => {
    const y = k*step+20
    let x = 0
    return `<text class="mark" x="0" y="${y-8}">${name}</text>`+parts.filter(p => p.value > 0n).map(({value,color}) => {
      const wide = Number(value)/Number(whole)*width, from = x
      x += wide
      return `<rect class="${color}" x="${from}" y="${y}" width="${Math.max(2,wide-(x < width-1 ? 2 : 0))}" height="${size}" rx="${Math.min(4,wide/4)}"/>${wide > 46 ? `<text class="inside" x="${from+12}" y="${y+size/2+5}">${percentOf(value,whole,0)}</text>` : ''}`
    }).join('')
  }).join('')}
}

// One whole split into parts, as a thin bar for beside the figures. A small part still shows. scale is its length against the longest.
function splitBar(parts,scale=1) {
  const shown = parts.filter(p => p.value > 0n), whole = Number(shown.reduce((n,p) => n+p.value,0n))
  const sizes = shown.map(p => Math.max(Number(p.value)/whole,.012)), all = sizes.reduce((n,s) => n+s,0)
  let x = 0
  return `<svg class="split" width="${Math.max(2,scale*100)}%" height="8" aria-hidden="true">${sizes.map((size,i) => {
    const from = x, wide = size/all*100
    x += wide
    return `<rect class="${shown[i].color}" x="${from}%" width="${wide}%" height="100%"/>${i ? `<rect class="gap" x="${from}%" width="2" height="100%"/>` : ''}`
  }).join('')}</svg>`
}

// Bars one above the other on the same scale, to compare two amounts within a row.
function pairBar(amounts,most) {
  return `<svg class="pairBar" height="${amounts.length*9-2}" aria-hidden="true">${amounts.map(({value,color},i) => value > 0n ? `<rect class="${color}" y="${i*9}" width="${Math.max(.6,Number(value)/Number(most)*100)}%" height="7" rx="3"/>` : '').join('')}</svg>`
}

// The same upright, for above a column of figures.
function twinColumns(amounts,most) {
  const size = 62/amounts.length
  return `<svg class="twin" height="72" aria-hidden="true">${amounts.map(({value,color},i) => {
    const tall = value > 0n ? Math.max(1,Number(value)/Number(most)*72) : 0
    return `<rect class="${color}" x="${19+i*size+(i ? 1 : 0)}%" width="${size-1}%" y="${72-tall}" height="${tall}" rx="2"/>`
  }).join('')}</svg>`
}

// Amounts from the largest down, each with a bar. rows are {name,value,note}.
function rankBars(rows,color) {
  const most = Number(rows.reduce((n,r) => r.value > n ? r.value : n,1n))
  return `<ul class="ranks">${rows.map(r => `<li><span>${r.name}</span><b>${r.note}</b><svg aria-hidden="true"><rect class="${color}" width="${Math.max(.6,Number(r.value)/most*100)}%" height="100%" rx="4"/></svg></li>`).join('')}</ul>`
}

// How much of something is used. pace marks how much of the time has gone.
function meterBar(percent,color,pace) {
  return `<svg class="meter ${color}" height="8" aria-hidden="true"><rect class="track" width="100%" height="100%"/><rect class="fill" width="${Math.min(100,Math.max(0,percent))}%" height="100%" rx="4"/>${pace == null ? '' : `<rect class="pace" x="${Math.min(99.4,pace)}%" width="2" height="100%"/>`}</svg>`
}

// A small line, or small columns with the newest one standing out, for beside a figure.
function sparkLine(values,color) {
  const amounts = values.map(Number), low = Math.min(0,...amounts), high = Math.max(0,...amounts), y = v => 28-(v-low)/(high-low || 1)*26
  const path = 'M'+amounts.map((v,i) => `${(i/(amounts.length-1 || 1)*100).toFixed(2)} ${y(v).toFixed(2)}`).join('L')
  return `<svg class="spark" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><path class="area ${color}" d="${path}L100 ${y(0)}L0 ${y(0)}Z"/><path class="line ${color}" d="${path}"/></svg>`
}
function sparkColumns(values,color) {
  const amounts = values.map(Number), low = Math.min(0,...amounts), high = Math.max(0,...amounts), y = v => 30-(v-low)/(high-low || 1)*30, slot = 100/amounts.length
  return `<svg class="spark" aria-hidden="true">${amounts.map((v,i) => `<rect class="${color}${i === amounts.length-1 ? '' : ' past'}" x="${slot*i}%" width="${slot*.72}%" y="${Math.min(y(v),y(0))}" height="${Math.max(1,Math.abs(y(v)-y(0)))}" rx="1.5"/>`).join('')}</svg>`
}

// Draws a chart in the box now and whenever its width changes. Pointing at a place, or reaching it with the arrow keys, shows tip(i).
// say(i) is the same in words for a screen reader. open(i) is what choosing it does, and where(i) names what that opens.
// chosen is where the keys start, or else at the newest. fill takes the height left in the card.
function showChart(box,{name,draw,tip,say,open,where,chosen,jump=1,fill}) {
  box.classList.add('chart',...(fill ? ['fill'] : []))
  box.innerHTML = `<div class="picture"></div><div class="point" hidden></div><div class="tip" hidden></div>${tip ? `<div class="reader${open ? ' opens' : ''}" tabindex="0" role="slider" aria-label="${name}${open ? '. Press Enter to open one' : ''}" aria-valuemin="1"></div>` : ''}`
  const [picture,point,bubble,reader] = box.children
  let width = 0, room, at = [], here = null
  function paint(paper) {
    const wide = paper || box.clientWidth, tall = fill ? box.clientHeight : undefined
    if (!wide || wide === width && tall === room) return
    width = wide
    room = tall
    const {svg,height,at:places} = draw(width,tall)
    at = places
    picture.innerHTML = `<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">${svg}</svg>`
    leave()
    if (!reader) return
    reader.setAttribute('aria-valuemax',at.length)
    tell(first())
  }
  const first = () => chosen ?? at.length-1
  function tell(i) {
    reader.setAttribute('aria-valuenow',i+1)
    reader.setAttribute('aria-valuetext',say(i))
  }
  function leave() {
    here = null
    point.hidden = bubble.hidden = true
  }
  function show(i,by) {
    here = i
    const {x,y,width:slot} = at[i]
    point.hidden = bubble.hidden = false
    point.className = slot ? 'point band' : 'point'
    point.style.left = (slot ? x-slot/2 : x)+'px'
    point.style.width = slot ? slot+'px' : ''
    point.style.setProperty('--y',y+'px')
    bubble.innerHTML = tip(i)+(open && i !== chosen ? `<small>${{touch:'Tap again',key:'Press Enter'}[by] ?? 'Click'} to see ${where(i)}</small>` : '')
    const right = x+16+bubble.offsetWidth < width
    bubble.style.left = Math.max(0,right ? x+14 : x-14-bubble.offsetWidth)+'px'
    tell(i)
  }
  if (reader) {
    const nearest = event => {
      const x = event.clientX-box.getBoundingClientRect().left
      return at.reduce((best,p,i) => Math.abs(p.x-x) < Math.abs(at[best].x-x) ? i : best,0)
    }
    let ready = false // On a touch screen the first tap shows a place and the second opens it.
    reader.onpointerdown = event => {
      const i = nearest(event)
      ready = i === here
      show(i,event.pointerType)
    }
    reader.onpointermove = event => {
      const i = nearest(event)
      if (i === here) return
      ready = false
      show(i,event.pointerType)
    }
    reader.onpointerleave = event => { if (event.pointerType !== 'touch' && !reader.matches(':focus-visible')) leave() }
    reader.onclick = () => { if (open && ready && here !== chosen) open(here) }
    reader.onfocus = () => { if (here === null) show(first(),'key') }
    reader.onblur = leave
    reader.onkeydown = event => {
      const from = here ?? first(), by = {ArrowLeft:-jump,ArrowDown:-jump,ArrowRight:jump,ArrowUp:jump,PageUp:jump*4,PageDown:-jump*4}[event.key]
      const to = event.key === 'Home' ? 0 : event.key === 'End' ? at.length-1 : by && Math.min(at.length-1,Math.max(0,from+by))
      if (to !== undefined) show(to,'key')
      else if (event.key === 'Escape') leave()
      else if (open && here !== null && (event.key === 'Enter' || event.key === ' ')) { if (here !== chosen) open(here,true) }
      else return
      event.preventDefault()
    }
  }
  // Paper is narrower than most windows, so a chart drawn for the window would print with tiny words.
  if (!fill) box.addEventListener('paper',event => paint(event.detail))
  new ResizeObserver(() => paint()).observe(box)
  paint()
}
if (typeof window !== 'undefined') for (const [name,width] of [['beforeprint',720],['afterprint',0]]) {
  window.addEventListener(name,() => document.querySelectorAll('.chart').forEach(box => box.dispatchEvent(new CustomEvent('paper',{detail:width}))))
}

const monthNames = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const monthLabel = day => [monthNames[day.slice(5,7)-1],day.slice(0,4)]
const monthStart = (day,back=0) => new Date(Date.UTC(day.slice(0,4),day.slice(5,7)-1-back)).toISOString().slice(0,10)
const monthEnd = day => new Date(Date.UTC(day.slice(0,4),day.slice(5,7),0)).toISOString().slice(0,10)
const dayLabel = day => `${monthLabel(day)[0]} ${Number(day.slice(8))}, ${day.slice(0,4)}`
// Jan – Dec 2026, or Jul 2026 – Jun 2027
function monthSpan(first,last) {
  const [a,b] = [monthLabel(first),monthLabel(last)]
  return (a[1] !== b[1] ? a.join(' ')+' – ' : a[0] !== b[0] ? a[0]+' – ' : '')+b.join(' ')
}

if (typeof module !== 'undefined') module.exports = {shortMoney,percentOf,axisTicks,columnPath,columnChart,balanceChart,stepChart,shareChart,splitBar,pairBar,twinColumns,rankBars,meterBar,sparkLine,sparkColumns,monthLabel,monthStart,monthEnd,dayLabel,monthSpan}
