const fs=require('fs')
const setup=fs.readFileSync('tools/pruebas/preview.cjs','utf8').split(" console.log(")[0];
eval(setup+`
 const link=name=>page.getByRole('link',{name,exact:true}).click();
 const button=name=>page.getByRole('button',{name,exact:true}).click();
 const shot=name=>page.screenshot({path:'tmp/'+name+'.png'});
 const mask=page.locator('.reference-mask');
 page.on('pageerror',err=>console.log(err.message.slice(0,120)));
 await link('Inspecciones');
 await button('Nueva inspección');
 await page.getByRole('dialog').waitFor();
 await shot('modal-visita');
 await page.keyboard.press('Escape');
 await page.getByText('Desgaste junto a la ventana · Simulación',{exact:true}).click();
 await mask.waitFor();
 await page.waitForTimeout(300);
 await shot('inspeccion-final');
 const initial=await mask.boundingBox();
 await page.getByLabel('Recuadros').uncheck();
 await page.getByLabel('Máscaras').uncheck();
 if(await mask.count())throw Error('No se ocultó la máscara');
 await page.getByLabel('Máscaras').check();
 await button('Reproducir video');
 await page.waitForFunction(()=>document.querySelector('.inspection-picture video').currentTime>7.1);
 await button('Pausar video');
 const moved=await mask.boundingBox();
 console.log('Desplazamiento',initial.y,moved.y);
 if(!(moved.y<initial.y-15))throw Error('La máscara no se mueve');
 await link('Volver a Inspecciones');
 await page.getByText('Fisura en fachada norte · Simulación',{exact:true}).click();
 await mask.waitFor();
 await shot('foto-final');
 await link('Órdenes');
 await page.getByText('Fisura en fachada norte',{exact:true}).first().click();
 await page.getByRole('button',{name:'Registrar intervención',exact:true}).waitFor();
 await shot('orden-final');
 await button('Editar asignación');
 await shot('modal-orden');
 await page.keyboard.press('Escape');
 await link('Volver a Órdenes');
 await button('Cerrar sesión');
 await page.waitForURL('**/login');
 }finally{await b.close()}
})()`)
