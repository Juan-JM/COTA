exec(open("tools/muestras/ejemplos.py",encoding="utf8").read().split("try:\n example(")[0])
try:
 first=next(x for x in call('/visits') if x['scope']=='Fisura en el muro exterior · Simulación')
 rev='/visits/'+first['id']+'/review'
 summary=call(rev)
 if summary['groups'][0]['review']['decision']=='confirmed':
  if summary['state']=='partial':call(rev+'/reopen',dict(reason='La toma no tiene nitidez suficiente.'),{'If-Match':str(summary['version'])})
  summary=call(rev)
  call(rev+'/cases/'+summary['groups'][0]['id'],dict(decision='needs_evidence',reason='La zona está desenfocada. Repetir la toma de frente y con luz uniforme.'),{'If-Match':str(summary['version'])})
 summary=call(rev)
 if summary['state']=='reviewable':call(rev+'/approve',dict(mode='partial',coverage_confirmed=False,reason='Se solicita una segunda visita para obtener una toma nítida.',pending=['Repetir la fotografía del muro norte.']),{'If-Match':str(summary['version'])})
 example('Cedros','Residencial Los Cedros','Fachada norte','Fisura en fachada norte',2,'high','approved',3)
 second=next(x for x in call('/visits') if x['scope']=='Fisura en fachada norte · Simulación')
 path='/visits/'+second['id']
 summary=call(path+'/review')
 assert summary['state']=='approved'
 if not any(o['visit_id']==second['id'] for o in call('/orders')):
  call('/orders',dict(visit_id=second['id'],approval_id=summary['approval']['id'],group_id=summary['groups'][0]['id'],assignee_id=me['id'],due_on=str(now.date()+timedelta(days=7)),instructions='Simulación. Documentar el estado de la fisura y solicitar una evaluación técnica de la fachada norte.'))
 if not call(path+'/reports')['reports']:call(path+'/reports',{})
 print('Orden e informe en borrador',len(call('/orders')),len(call(path+'/reports')['reports']))
finally:call('/auth/logout',{})
