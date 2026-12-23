// Shows one topic at a time, and searches them all. Without this file the help page is still complete, as one long page.
{
  const topics = [...document.querySelectorAll('.topic')], find = document.querySelector('#find'), results = document.querySelector('#results')
  const links = [...document.querySelectorAll('nav a')], menu = document.querySelector('nav details')
  const narrow = matchMedia('(max-width:860px)')
  const words = text => text.toLowerCase().split(/\s+/).filter(Boolean)

  function show() {
    const spot = document.getElementById(decodeURIComponent(location.hash.slice(1))) || topics[0], topic = spot.closest('.topic') || topics[0]
    results.hidden = true
    for (const t of topics) t.hidden = t !== topic
    for (const a of links) a.hash.slice(1) === topic.id ? a.setAttribute('aria-current','page') : a.removeAttribute('aria-current')
    document.title = (topic === topics[0] ? '' : topic.querySelector('h1').textContent+' · ')+'Ledger help'
    menu.open = !narrow.matches
    spot === topic ? scrollTo(0,0) : (spot.closest('h2,h3') || spot).scrollIntoView()
  }

  // Each heading with the text below it, up to the next heading.
  const parts = topics.slice(1).flatMap(topic => {
    const found = [{id:topic.id,topic:topic.querySelector('h1').textContent,title:'',text:''}]
    for (const box of topic.children) {
      if (/^H[23]$/.test(box.tagName)) found.push({...found[0],id:box.id,title:box.textContent,text:''})
      else if (box.tagName !== 'H1') found.at(-1).text += ' '+(box.tagName === 'P' ? [box] : [...box.querySelectorAll('td,li,p')]).map(n => n.textContent).join(' ')
    }
    return found
  })

  function marked(text,search) {
    const box = document.createDocumentFragment()
    const pattern = new RegExp('('+search.map(w => w.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')+')','i')
    text.split(pattern).forEach((piece,i) => {
      const node = i%2 ? document.createElement('mark') : document.createTextNode(piece)
      if (i%2) node.textContent = piece
      box.append(node)
    })
    return box
  }

  function search() {
    const wanted = words(find.value)
    if (!wanted.length) return show()
    const score = p => {
      const title = (p.topic+' '+p.title).toLowerCase(), text = p.text.toLowerCase()
      return wanted.every(w => title.includes(w) || text.includes(w)) ? wanted.reduce((n,w) => n+(title.includes(w) ? 5 : 1),p.title ? 0 : 1) : 0
    }
    const found = parts.map(p => [score(p),p]).filter(([n]) => n).sort((a,b) => b[0]-a[0]).slice(0,20)
    for (const t of topics) t.hidden = true
    const heading = document.createElement('h1'), list = document.createElement('div')
    heading.textContent = found.length ? 'Search results' : 'Nothing found'
    for (const [,p] of found) {
      const a = document.createElement('a'), title = document.createElement('b'), note = document.createElement('small')
      const at = Math.max(0,...wanted.map(w => p.text.toLowerCase().indexOf(w)))
      const from = at > 60 ? p.text.indexOf(' ',at-50)+1 : 0
      a.href = '#'+p.id
      title.append(marked(p.title ? p.topic+' · '+p.title : p.topic,wanted))
      note.append(marked((from ? '…' : '')+p.text.slice(from,from+170).trim()+(p.text.length > from+170 ? '…' : ''),wanted))
      a.append(title,note)
      list.append(a)
    }
    if (!found.length) {
      const tip = document.createElement('p')
      tip.textContent = 'Try another word, such as invoice, statement or refund.'
      results.replaceChildren(heading,tip)
    } else results.replaceChildren(heading,list)
    results.hidden = false
    scrollTo(0,0)
  }

  find.hidden = false
  find.oninput = search
  results.onclick = event => {
    if (event.target.closest('a')) {
      find.value = ''
      show()
    }
  }
  addEventListener('hashchange',() => { find.value = ''; show() })
  addEventListener('beforeprint',() => { menu.open = true })
  // Opened from the folder, there is no Ledger running behind this page.
  if (location.protocol === 'file:') document.querySelector('.back').hidden = true
  if (topics.length) show()
}
