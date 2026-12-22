const fs=require("fs")
const setup=fs.readFileSync("tools/pruebas/preview.cjs","utf8").split(" console.log(")[0]
eval(setup+`
const shot=async n=>{await page.waitForTimeout(850);await page.screenshot({path:"tmp/poblado-"+n+".png"})}
const go=async name=>page.getByRole('link',{name,exact:true}).click()
const errors=[];page.on("pageerror",e=>errors.push(e.message))
await shot('panel')
await go("Avisos");await page.locator('.notice-target').first().waitFor()
console.log('avisos',await page.locator('.notice-target').count(),await page.locator('.notice-target').first().innerText())
await go("Inmuebles");await page.locator("img.facade").first().waitFor();await page.waitForTimeout(1600);await shot('inmuebles')
await go("Inspecciones")
const filter=page.getByLabel("Buscar inspecciones")
await filter.fill('luna')
await page.getByLabel("Estado de la inspección").selectOption('reviewable')
console.log(await page.locator('.visit-count').innerText())
for(const width of [390,1280]){
 await page.setViewportSize({width,height:880})
 console.log(width, await page.evaluate(()=>document.documentElement.scrollWidth))
}
await page.getByRole('link',{name:/Casa La Luna/}).first().click()
await page.locator('.inspection-thumbs button').filter({hasText:'Recorrido'}).first().click()
await page.locator('.pilot-list button').filter({hasText:'Posible desprendimiento'}).first().click()
await page.locator('.pilot-mask').first().waitFor()
if(await page.locator('.pilot-mask').count()!==1)throw Error('Fallo de aislamiento')
await shot('luna')
console.log(page.url())
await page.getByRole('button',{name:/Ver todas las zonas/}).click()
if(await page.locator('.pilot-mask').count()<2)throw Error('No se restauraron las máscaras')
await page.getByRole('button',{name:'Ocultar sugerencias'}).click()
if(await page.locator('.pilot-mask').count()!==0)throw Error('Quedaron marcas')
console.log('errores',errors)
}finally{await b.close()}
})()`)
