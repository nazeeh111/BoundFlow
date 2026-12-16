// Unit-test the generated view and controls without a browser or network.
// Only run against the example generated from this repository.
import {readFileSync} from 'node:fs'
import {strict as assert} from 'node:assert'
import {runInNewContext} from 'node:vm'
const page = readFileSync(process.argv[2], "utf8")
const ids = [...page.matchAll(/ id="([a-z]+)"/g)].map(m=>m[1])
const elements = Object.fromEntries(ids.map(id=>[id,{
  setAttribute(k,v){this[k]=v},
  add(o){this.value ??= o.value},
  style:{}
}]))
const document = {getElementById:id=>elements[id]}
class Option { constructor(text,value){this.value=value} }
const script=page.split("<script>")[1].split("</script>")[0]
runInNewContext(script,{document,Option},{timeout:5000})
const ui=elements
assert.equal(ui.event.textContent,"Arrival 5")
assert.match(ui.hedge.innerHTML,/85000 C/)
assert.match(ui.hedge.innerHTML,/1\/15/)
assert.match(ui.metrics.innerHTML,/1420\/3/)
assert.match(ui.changes.textContent,/90000 C ask withdrawn/)
assert.match(ui.caption.textContent,/lost a quoted leg/)
ui.prev.onclick()
assert.match(ui.hedge.innerHTML,/90000 C/)
assert.match(ui.metrics.innerHTML,/280/)
ui.contract.value="Spread"
ui.contract.onchange()
assert.match(ui.metrics.innerHTML,/250/)
ui.lower.onclick()
assert.match(ui.hedge.innerHTML,/negated/)
ui.upper.onclick()
for(let n=0;n<3;n++)ui.next.onclick()
assert.equal(ui.price.textContent,"Proved inconsistency")
assert.equal(ui.lawtitle.textContent,"Hypothetical repair")
ui.next.onclick()
ui.next.onclick()
assert.match(ui.changes.textContent,/Sequence gap/)
assert.match(ui.metrics.innerHTML,/1000/)
console.log("Workbench state and control tests passed")
