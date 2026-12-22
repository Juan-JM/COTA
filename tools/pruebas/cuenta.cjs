const fs=require("fs")
const setup=fs.readFileSync('tools/pruebas/preview.cjs','utf8').split(" console.log(")[0]
eval(setup+`
const shot=async name=>{await page.evaluate(()=>document.fonts.ready);await page.waitForTimeout(750);await page.screenshot({path:"tmp/poblado-"+name+".png"})}
await shot("panel")
for(const [name,key] of [["Inmuebles","inmuebles"],["Inspecciones","inspecciones"],["Tendencias","tendencias"],["Avisos","avisos"]]){
 await page.getByRole('link',{name,exact:true}).click()
 await shot(key)
 console.log(key,(await page.locator('main').innerText()).slice(0,135))
}
}finally{await b.close()}
})()`)
