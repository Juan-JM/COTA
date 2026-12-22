const {chromium}=require('../../apps/web/node_modules/playwright'),{pathToFileURL}=require('url'),assert=require('assert/strict')
;(async()=>{
const browser=await chromium.launch({args:['--disable-gpu']})
try{
const page=await browser.newPage({viewport:{width:1350,height:940}}),errors=[]
page.on('pageerror',e=>errors.push(e.message))
await page.goto(pathToFileURL('tmp/motores/comparativa81.html').href)
assert.equal(await page.locator('#idx option').count(),81)
for(const [kind,n,id] of [['crack',32,34],['surface_loss',19,80],['stain',13,0]]){
 await page.selectOption('#kind',kind)
 assert.equal(await page.locator('#idx option').count(),n)
 if(id)await page.selectOption('#idx',String(id))
 await page.evaluate(()=>Promise.all([...document.images].map(x=>x.decode())))
 await page.screenshot({path:'tmp/motores/'+kind+'.png',fullPage:true})
 await page.locator('.photo').first().click()
 await page.locator('#toggle').uncheck()
 await page.locator('#toggle').check()
 await page.keyboard.press('Escape')
 await page.selectOption('#group','neg')
 assert.equal(await page.locator('#idx option').count(),12)
 await page.selectOption('#group','vid')
 assert.equal(await page.locator('#idx option').count(),21)
 await page.selectOption('#group','all')
}
assert.deepEqual(errors,[]); console.log('Galería verificada')
}finally{await browser.close()}
})()
