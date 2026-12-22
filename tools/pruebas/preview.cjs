const {chromium}=require('../../apps/web/node_modules/playwright');
const cred=require('fs').readFileSync('.env.pruebas','utf8');
(async()=>{
 const b=await chromium.launch();
 try{
 const page=await b.newPage({viewport:{width:1440,height:990}});
 page.setDefaultTimeout(12000);
 await page.goto('http://127.0.0.1:5173/login');
 await page.getByLabel('Correo electrónico').fill(cred.match(/^COTA_TEST_EMAIL=(.+)$/m)[1].trim());
 await page.getByLabel('Contraseña',{exact:true}).fill(cred.match(/^COTA_TEST_PASSWORD=(.+)$/m)[1].trim());
 await page.getByRole('button',{name:'Iniciar sesión'}).click();
 await page.waitForURL('**/dashboard');
 await page.locator('.dashboard-charts').waitFor();
 console.log(await page.locator('.dashboard-charts').innerText());
 await page.evaluate(()=>document.fonts.ready);
 await page.screenshot({path:'tmp/resumen.png'});
 await page.getByRole('link',{name:'Inmuebles',exact:true}).click();
 await page.getByText('Residencial Los Cedros',{exact:true}).first().waitFor();
 await page.screenshot({path:'tmp/inmuebles.png'});
 await page.getByRole('button',{name:'Cerrar sesión'}).click();
 await page.waitForURL('**/login');
 }finally{await b.close()}
})()
