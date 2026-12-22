const fs=require("fs")
const setup=fs.readFileSync("tools/pruebas/preview.cjs","utf8").split(" console.log(")[0]
eval(setup+`
const errors=[];page.on('pageerror',e=>errors.push(e.message))
for(const route of ['orders','reports','team','settings','subscription','insights','notifications','buildings','inspections','dashboard']){
 await page.goto('http://127.0.0.1:5173/'+route)
 await page.locator('main h1').first().waitFor()
 await page.waitForTimeout(600)
 await page.screenshot({path:'tmp/audit-'+route+'.png'})
 console.log(route,(await page.locator('main').innerText()).slice(0,75).replaceAll('\n',' '))
}
console.log('errores',errors)
}finally{await b.close()}
})()`.replace("replaceAll('\n'", "replaceAll('\\n'"))
