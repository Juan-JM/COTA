const fs=require('fs')
const setup=fs.readFileSync("tools/pruebas/preview.cjs","utf8").split(" console.log(")[0]
eval(setup+`
const errors=[];page.on('pageerror',e=>errors.push(e.message))
const origin=await page.evaluate(()=>performance.timeOrigin)
for(const [name,slug] of Object.entries({Panel:'dashboard',Tendencias:'insights',Administración:'team',Suscripción:'subscription',Configuración:'settings',Avisos:'notifications',Inmuebles:'buildings',Inspecciones:'inspections',Órdenes:'orders',Informes:'reports'})){
 await page.getByRole('link',{name,exact:true}).first().click()
 await page.waitForURL('**/'+slug)
 await page.locator('main h1').first().waitFor()
 await page.waitForTimeout(500)
 for(const width of [1360,900,375]){
  await page.setViewportSize({width,height:850})
  await page.waitForTimeout(130)
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth)
  if(overflow>0)errors.push([slug,width,overflow])
  if(width===1360||(["team","notifications","insights"].includes(slug)&&width===375))await page.screenshot({path:'tmp/nav-'+slug+'-'+width+'.png'})
 }
 await page.setViewportSize({width:1360,height:850})
 if(slug==='notifications'){
 const only=page.getByLabel("Solo sin leer");await only.check();if(await page.locator('[data-unread=false]').count())errors.push('filtro')
 await only.uncheck();console.log('avisos',await page.locator('.notice-row').count())
 }
}
if(await page.evaluate(()=>performance.timeOrigin)!==origin)errors.push('recarga')
console.log('errores',errors)
await page.getByRole('button',{name:'Cerrar sesión'}).click(); await page.waitForURL('**/login')
}finally{await b.close()}
})()`)
