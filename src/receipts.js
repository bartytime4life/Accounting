const fileLimit = 3*1024*1024, fileKinds = ['application/pdf','image/jpeg','image/png']

// The size to draw a photo at, so its longer side is no more than this.
function fitPhoto(width,height,most=2000) {
  const scale = Math.min(1,most/Math.max(width,height))
  return [Math.max(1,Math.round(width*scale)),Math.max(1,Math.round(height*scale))]
}

const fileSize = bytes => bytes < 1048576 ? Math.max(1,Math.round(bytes/1024))+' KB' : (bytes/1048576).toFixed(1)+' MB'

// Phone photos are far larger than a receipt needs, so big ones are made smaller first.
async function shrinkPhoto(file) {
  if (file.type === 'application/pdf' || file.size < 700000) return file
  const photo = await createImageBitmap(file), canvas = document.createElement('canvas')
  ;[canvas.width,canvas.height] = fitPhoto(photo.width,photo.height)
  const pen = canvas.getContext('2d')
  pen.fillStyle = '#fff'
  pen.fillRect(0,0,canvas.width,canvas.height)
  pen.drawImage(photo,0,0,canvas.width,canvas.height)
  photo.close()
  const small = await new Promise(done => canvas.toBlob(done,'image/jpeg',0.85))
  return small && small.size < file.size ? new File([small],file.name.replace(/\.[^.]*$/,'')+'.jpg',{type:'image/jpeg'}) : file
}

async function attachFile(document,file) {
  if (!fileKinds.includes(file.type)) throw Error(file.name+' is not a PDF, JPEG or PNG file.')
  const small = await shrinkPhoto(file).catch(() => { throw Error(file.name+' could not be read.') })
  if (small.size > fileLimit) throw Error(file.name+' is larger than 3 MB.')
  const data = await new Promise((done,fail) => {
    const reader = new FileReader()
    reader.onload = () => done(reader.result.slice(reader.result.indexOf(',')+1))
    reader.onerror = () => fail(Error(file.name+' could not be read.'))
    reader.readAsDataURL(small)
  })
  await sendFile({document,name:small.name.length > 120 ? small.name.slice(-120) : small.name,data})
}

async function sendFile(body) {
  const response = await fetch('receipts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)})
  if (!response.ok) throw Error(await response.json())
}

// The part of an invoice or bill that lists its files.
function fileSection(files,readOnly,esc) {
  if (readOnly && !files.length) return ''
  return `<h3>Files</h3>${files.map(f => `<p class="fileRow"><a href="receipts/${f.id}" target="_blank" rel="noopener">${esc(f.name)}</a> <small>${fileSize(f.size)}</small>
    ${readOnly ? '' : `<button type="button" data-unfile="${f.id}" aria-label="Remove ${esc(f.name)}">Remove</button>`}</p>`).join('')}
    ${readOnly ? '' : `<label>Attach receipts<input type="file" id="attach" multiple accept="${fileKinds.join(',')}"><small>PDF, JPEG or PNG, up to 3 MB each. Large photos are made smaller.</small></label>`}`
}
if (typeof module !== 'undefined') module.exports = {fitPhoto,fileSize,fileSection}
