"""Catálogo permitido y selección determinista; nunca cambia de pagador."""
from typing import Annotated, Literal
from fastapi import HTTPException
from pydantic import StringConstraints
from . import model_catalog
from .google_account import connection_matches
from .onboarding import StrictBody

Effort = Literal['low','medium','high']
# 'auto', una calidad (los tres huecos de siempre) o un modelo de «Avanzado» del catálogo vivo;
# que exista y esté comprobado lo decide resolve().
Model = Annotated[str, StringConstraints(pattern=r'^(auto|[a-z][a-z0-9.\-]{2,60})$')]
FLASH='gemini-3.5-flash'
LITE='gemini-3.5-flash-lite'
PRO='gemini-3.1-pro-preview'
# Decisión del dueño (10-12-2026): el cliente nunca ve ni elige modelos, elige CALIDAD. Cada
# hueco es una calidad del chat; el modelo real lo asigna model_catalog (live_id) y cambia solo.
# Decisión del dueño (11-12-2026): avisar de que los modelos grandes tardan, por qué, y qué usar a diario.
SLOW_NOTE=('La mejor calidad para análisis complejos · puede tardar hasta 20 s en empezar: Google comparte '
           'este modelo entre muchos clientes y a veces no tiene capacidad libre. Para el día a día, Auto.')
SLOW_FAMILIES=('gemini-4-','gemini-3.1-pro')
MODELS=[
 {'id':FLASH,'label':'Calidad media','short':'Media','detail':'Trabajo habitual y herramientas de Uony'},
 {'id':LITE,'label':'Calidad baja','short':'Baja','detail':'Tareas sencillas, respuestas ágiles y más económicas'},
 {'id':PRO,'label':'Calidad alta','short':'Alta','detail':SLOW_NOTE},
]
EFFORTS=[{'id':'low','label':'Bajo'},{'id':'medium','label':'Medio'},{'id':'high','label':'Alto'}]
POLICY='Recomendado para el día a día: responde en segundos. Auto usa la calidad baja en razonamiento Bajo y la media en Medio o Alto. Si esa opción no está comprobada, usa la media. La alta solo se elige manualmente. Uonify asigna y actualiza el modelo de Google de cada calidad. No cambia de calidad tras un error.'

class Preferences(StrictBody):
    model: Model = 'auto'
    effort: Effort = 'medium'


def options(connection,user):
    cloud=connection.execute('SELECT status,project_id,google_subject,project_check FROM google_cloud_connections WHERE user_id=%s',(user['id'],)).fetchone()
    rows=[]
    if connection_matches(user, cloud) and cloud['status']=='connected' and (cloud['project_check'] or {}).get('ready'):
        rows=connection.execute("SELECT model,effort FROM uony_model_checks WHERE user_id=%s AND project_id=%s AND google_subject=%s",(user['id'],cloud['project_id'],cloud['google_subject'])).fetchall()
    models=[{**m,'efforts':[e['id'] for e in EFFORTS if any(r['model']==m['id'] and r['effort']==e['id'] for r in rows)]} for m in MODELS]
    # Las calidades alta y baja usan modelos que el vigilante ya probó en Google: si la cuenta
    # tiene comprobada la media, se ofrecen con sus mismos razonamientos (antes solo la media).
    checked=next((m['efforts'] for m in models if m['id']==FLASH),[])
    models=[{**m,'efforts':m['efforts'] or (list(checked) if m['id'] in (LITE,PRO) else [])} for m in models]
    models=[m for m in models if m['efforts']]
    # «Avanzado» (decisión del dueño, 10-12-2026): cualquier modelo de chat del catálogo, con su
    # precio. Corre en el mismo proyecto y con los razonamientos comprobados de la calidad media.
    medium=next((m['efforts'] for m in models if m['id']==FLASH),[])
    if medium:
        for option in model_catalog.catalog_options('chat'):
            if option['id'] in (FLASH,LITE,PRO):
                continue  # Ya está como calidad: el mismo id no se repite.
            parts=[f"{option['price']:g} US$ por 1M de tokens de salida"] if option['price'] else []
            if option['quality']:
                parts.append(f"hoy es la calidad {option['quality']}")
            models.append({'id':option['id'],'label':option['name'],'short':option['name'],
                           'detail':' · '.join(parts+(['puede tardar hasta 20 s en empezar (capacidad de Google)']
                                                       if option['id'].startswith(SLOW_FAMILIES) else []))
                                    or 'Modelo de Google',
                           'efforts':list(medium),'group':'advanced'})
    saved=connection.execute('SELECT model,effort FROM uony_preferences WHERE user_id=%s',(user['id'],)).fetchone()
    return {'models':models,'efforts':EFFORTS,'preferences':saved or {'model':'auto','effort':'medium'},'autoPolicy':POLICY}


def resolve(model,effort,catalog):
    allowed={m['id']:m['efforts'] for m in catalog['models']}
    advanced={m['id']:m['label'] for m in catalog['models'] if m.get('group')=='advanced'}
    if model in advanced:
        if effort not in allowed[model]:
            raise HTTPException(409,detail={'error':'model_not_checked','message':'Esta combinación de modelo y razonamiento no está comprobada en tu cuenta. Elige una opción disponible.'})
        # Se comprueba y registra como la calidad media; el modelo real lo pone set_chat_choice.
        return FLASH,f'Avanzado: {advanced[model]}'
    actual=model
    reason='Elección manual'
    if model=='auto':
        actual=LITE if effort=='low' and effort in allowed.get(LITE,[]) else FLASH
        reason='Auto: tarea ágil con calidad baja' if actual==LITE else 'Auto: trabajo general con calidad media'
    if effort not in allowed.get(actual,[]):
        raise HTTPException(409,detail={'error':'model_not_checked','message':'Esta combinación de modelo y razonamiento no está comprobada en tu cuenta. Elige una opción disponible.'})
    return actual,reason
