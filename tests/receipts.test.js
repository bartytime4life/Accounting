const test = require('node:test')
const assert = require('node:assert/strict')
const {fitPhoto,fileSize,fileSection} = require('../src/receipts.js')

test('makes large photos smaller and leaves small ones alone', () => {
  assert.deepEqual([fitPhoto(4000,3000),fitPhoto(3000,4000),fitPhoto(800,600),fitPhoto(9000,1)],[[2000,1500],[1500,2000],[800,600],[2000,1]])
})

test('lists files and lets only editors change them', () => {
  const esc = s => s.replaceAll('<','&lt;'), files = [{id:3,name:'<b>.pdf',size:2400000}]
  assert.match(fileSection(files,false,esc),/href="receipts\/3".*&lt;b>\.pdf[\s\S]*2\.3 MB[\s\S]*data-unfile="3"[\s\S]*id="attach"/)
  assert.ok(!/data-unfile|attach/.test(fileSection(files,true,esc)))
  assert.equal(fileSection([],true,esc),'')
  assert.equal(fileSize(10),'1 KB')
})
