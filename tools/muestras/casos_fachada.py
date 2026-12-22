exec(open('tools/muestras/poblar_fachadas.py',encoding='utf8').read().split('try:\n for r in specs')[0])
def case(code,rect,label,cls,priority,task,days,partial):
 b=next(x for x in call('/buildings') if x['code']==code)
 row=next(r for r in specs if r[0]==code)
 v=next(x for x in call('/visits') if x['building_id']==b['id'] and x['scope']==row[4])
 path='/visits/'+v['id']
 info=call(path)
 m=next(x for x in info['media'] if x['name'].endswith('Vista general.jpg'))
 assert m['sha256']==sha(asset(row[6][0])[0].read_bytes())
 q=next(x for x in call(path+'/quality') if x['media_id']==m['id'])['result']
 box=[round(a*b) for a,b in zip(rect,[q['width'],q['height']]*2)]
 if not call(path+'/annotations'):
  call(path+'/annotations',dict(media_id=m['id'],pts=q['frames'][0]['pts'],box=box,label=label))
 rev=path+'/review'
 review=call(rev)
 group,=review['groups']
 if not group.get('review'):
  call(rev+'/cases/'+group['id'],dict(decision='confirmed',classification=cls,priority=priority,reason='Caso de práctica basado en fotografía pública. Descripción visual sin atribuir una causa.'),{'If-Match':str(review['version'])})
 review=call(rev)
 if not review['approval']:
  pending=[partial] if partial else []
  if not review['sectors'][0]['usable_frames']:pending.append('Repetir la captura de cerca con iluminación uniforme.')
  call(rev+'/approve',dict(mode='partial' if pending else 'approved',coverage_confirmed=not pending,reason='Expediente de práctica. Alcance limitado al paño exterior fotografiado.',pending=pending),{'If-Match':str(review['version'])})
 review=call(rev)
 if not any(o['visit_id']==v['id'] for o in call('/orders')):
  call('/orders',dict(visit_id=v['id'],approval_id=review['approval']['id'],group_id=group['id'],assignee_id=me['id'],due_on=str(now.date()+timedelta(days=days)),instructions=task))
 if not call(path+'/reports')['reports']:call(path+'/reports',{})
 print(code,review['state'],len(call(path+'/reports')['reports']),flush=True)
try:
 case('Broadstairs',[.51,.76,.44,.19],'Pérdida de acabado en la base del muro','surface_loss','medium','Documentar el área sin revestimiento y evaluar la reparación del zócalo.',4,None)
 case('SanJuan',[.04,.42,.28,.23],'Franja oscura junto a la bajante','stain','low','Revisar la bajante y comparar el paño tras un período seco.',14,None)
 case('Denver',[.15,.19,.18,.25],'Diferencia de color en el muro de terraza','stain','low','Obtener una vista frontal del cambio de color y contrastarla con la fachada lateral.',9,'Falta una toma frontal de detalle del muro superior.')
finally:call('/auth/logout',{})
