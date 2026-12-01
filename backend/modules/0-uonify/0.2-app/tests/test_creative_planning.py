"""Plan creativo desde la conversación real, sin llamada de generación multimedia."""
from uuid import uuid4

import pytest
from cryptography.fernet import Fernet
from psycopg.types.json import Jsonb
from pydantic import ValidationError

from conftest import client_for, login
from test_uony import ready
from app.creative_planning import (AUDITED_PROJECT, DECLARATIONS, RECIPES, VIDEO_MODELS, CreativeTools, PlanInput,
                                   model_choice_form, response)
from app.onboarding import DOCUMENTS


class Planner:
    def __init__(self):
        self.calls = 0

    def generate(self, token, project, history, status, model=None, effort=None):
        self.calls += 1
        assert project == 'project-fixture'
        result = status.call('prepare_creative_plan', {
            'recipe':'review_card', 'objective':'Preparar un anuncio de producto',
            'audience':'Personas que compran para su hogar',
            'offer':'Producto con características confirmadas',
            'assetNeeds':['foto real del producto']})
        assert result['prepared'] is True
        return 'Propuesta inicial.', {'calls':1,'attemptedCalls':1,'totalTokenCount':40}


class VideoPlanner:
    def __init__(self):
        self.calls=0

    def generate(self, token, project, history, status, model=None, effort=None):
        self.calls+=1
        assert project == AUDITED_PROJECT
        result=status.call('prepare_creative_plan', {
            'recipe':'cinematic_video','objective':'Una ciudad bajo la lluvia nocturna',
            'sourceMode':'uony_concept'})
        assert result['prepared'] is True
        return 'Borrador preparado.', {'calls':1,'attemptedCalls':1,'totalTokenCount':40}


def connect(client, google, db, config):
    ready(client, google, db)
    with db.connect() as connection:
        user = connection.execute('SELECT id FROM users WHERE google_subject=%s',
                                  (google.subject,)).fetchone()['id']
        connection.execute('''INSERT INTO google_cloud_connections
            (user_id,google_subject,email,refresh_encrypted,scope,project_id,project_check)
            VALUES(%s,%s,%s,%s,'cloud-platform','project-fixture',%s)''',
            (user,google.subject,google.email,
             Fernet(config.encryption_key).encrypt(b'fixture-refresh-only').decode(),
             Jsonb({'ready':True})))
        connection.execute('''INSERT INTO uony_model_checks
            (user_id,project_id,google_subject,model,effort)
            VALUES(%s,'project-fixture',%s,'gemini-3.5-flash','medium')''',
            (user,google.subject))
    return user


def test_creative_plan_chat_reentry_scope_and_deletion(environment):
    config,google,db=environment
    planner=Planner()
    with client_for(config,google,cloud=__import__('test_google_cloud').Cloud(),uony=planner) as client:
        user=connect(client,google,db,config)
        body={'requestId':str(uuid4()),'threadId':'creative_test',
              'text':'Prepara un anuncio para mi producto'}
        first=client.post('/api/uony/messages',json=body)
        assert first.status_code==200, first.text
        assert planner.calls==1
        assert 'reseña auténtica' in first.json()['reply']
        assert '0 USD' in first.json()['reply']
        same=client.post('/api/uony/messages',json=body)
        assert same.status_code==200 and planner.calls==1
        saved=client.get('/api/uony/threads/creative_test/creative-plan')
        assert saved.status_code==200
        plan=saved.json()['creativePlan']
        assert plan['recipe']=='review_card'
        assert plan['model']['model']=='gemini-3.1-flash-image'
        assert plan['plan']['modelSnapshot']==plan['model']
        assert plan['plan']['sourceSha256']==plan['sourceSha256']
        assert plan['spendLimitUsd']=='0.00'
        assert plan['productCurrent'] is True
        assert plan['projectCurrent'] is True
        assert len(client.get('/api/uony/threads').json()['threads'][0]['messages'])==2
        with db.connect() as connection:
            rows=connection.execute('SELECT count(*) AS n FROM uony_creative_plans WHERE user_id=%s',
                                    (user,)).fetchone()['n']
            assert rows==1
            connection.execute("UPDATE google_cloud_connections SET project_id='different-project' WHERE user_id=%s",
                               (user,))
        assert client.get('/api/uony/threads/creative_test/creative-plan').json()['creativePlan']['projectCurrent'] is False
        google.subject='another-user'; google.email='other@example.test'; login(client,google)
        assert client.get('/api/uony/threads/creative_test/creative-plan').status_code==403
        with db.connect() as connection:
            other=connection.execute('SELECT id FROM users WHERE google_subject=%s',
                                     (google.subject,)).fetchone()['id']
            connection.execute('UPDATE users SET onboarding_completed_at=now() WHERE id=%s',(other,))
            connection.execute('''INSERT INTO onboarding_profiles(user_id,data) VALUES(%s,%s)''',
                               (other,Jsonb({'ageRange':'25-34','role':'seller'})))
            for document,version in DOCUMENTS.items():
                connection.execute('''INSERT INTO consent_acceptances
                    (user_id,document_id,version) VALUES(%s,%s,%s)''',
                    (other,document,version))
            connection.execute('''INSERT INTO access_periods
                (id,user_id,kind,starts_at,ends_at,source_reference)
                VALUES(%s,%s,'trial',now(),now()+interval '1 day',%s)''',
                (uuid4(),other,'isolation-'+str(uuid4())))
        assert client.get('/api/uony/threads/creative_test/creative-plan').status_code==404
        google.subject='google-test-one';google.email='one@example.test';login(client,google)
        assert client.delete('/api/uony/threads/creative_test').status_code==200
        assert client.get('/api/uony/threads/creative_test/creative-plan').status_code==404
        with db.connect() as connection:
            assert connection.execute('SELECT count(*) AS n FROM uony_creative_plans WHERE user_id=%s',
                                      (user,)).fetchone()['n']==0


def test_video_plan_presents_model_question_in_existing_chat_form(environment):
    config,google,db=environment
    planner=VideoPlanner()
    with client_for(config,google,cloud=__import__('test_google_cloud').Cloud(),uony=planner) as client:
        user=connect(client,google,db,config)
        with db.connect() as connection:
            connection.execute('UPDATE google_cloud_connections SET project_id=%s WHERE user_id=%s',
                               (AUDITED_PROJECT,user))
            connection.execute('''INSERT INTO uony_model_checks
                (user_id,project_id,google_subject,model,effort)
                VALUES(%s,%s,%s,'gemini-3.5-flash','medium')''',
                (user,AUDITED_PROJECT,google.subject))
        answer=client.post('/api/uony/messages',json={'requestId':str(uuid4()),
            'threadId':'video_model_test','text':'Vídeo de una ciudad, desde cero; aún no elijo modelo.'})
        assert answer.status_code==200,answer.text
        assert answer.json()['conversationForm']['fields'][0]['options']==[
            'Veo 3.1 Fast','Veo 3.1','Omni 1.1 Flash']
        assert 'pendiente de tu elección' in answer.json()['reply']
        saved=client.get('/api/uony/threads/video_model_test/creative-plan').json()['creativePlan']
        assert saved['model']['selectionStatus']=='recommendation'
        assert saved['plan']['modelChoice'] is None
        with db.connect() as connection:
            connection.execute('''INSERT INTO uony_threads(user_id,id,title)
                VALUES(%s,'other_goal','Otro encargo')''',(user,))
        unrelated=client.post('/api/uony/assignments',json={
            'requestId':str(uuid4()),'threadId':'other_goal',
            'label':'Producto en Amazon','objective':'Preparar una ficha distinta'})
        assert unrelated.status_code==200,unrelated.text
        returned=client.get('/api/uony/threads/video_model_test/assignment-return')
        assert returned.status_code==200,returned.text
        assert returned.json()['resolution']=='none'
        assert returned.json()['assignments']==[]
        choice={'requestId':str(uuid4()),'threadId':'video_model_test',
                'text':'Elige el modelo de vídeo\n¿Con qué modelo quieres crear este vídeo?: Omni 1.1 Flash'}
        selected=client.post('/api/uony/messages',json=choice)
        assert selected.status_code==200,selected.text
        assert selected.json()['model']=='uonify-creative'
        assert 'Modelo elegido: gemini-omni-1.1-flash-preview' in selected.json()['reply']
        assert selected.json()['conversationForm'] is None
        assert planner.calls==1
        repeated=client.post('/api/uony/messages',json=choice)
        assert repeated.status_code==200 and repeated.json()['reply']==selected.json()['reply']
        assert planner.calls==1
        stored=client.get('/api/uony/threads/video_model_test/creative-plan').json()['creativePlan']
        assert stored['model']['selectionStatus']=='selected'
        assert stored['plan']['modelChoice']=='gemini-omni-1.1-flash-preview'
        assert stored['spendLimitUsd']=='0.00'


# Paso 5 del vídeo desde texto (28-11-2026): prepare_creative_plan ya no planifica vídeos. Un vídeo escrito lo prepara
# prepare_text_video, con su precio en € y la tarjeta «Para crear»; aquí se exige la retirada de la vía vieja (el
# selector de modelos, las referencias y la duración, con el USD a la vista). La retirada básica también está en
# test_uony_estudio_card_turn.py; estas cuatro la exigen con lo que probaba cada una de la vía vieja.
VIDEO_RECIPES = tuple(recipe for recipe, (_, _, medium) in RECIPES.items() if medium == 'vídeo')
PLAN_PROPERTIES = next(item for item in DECLARATIONS
                       if item['name'] == 'prepare_creative_plan')['parameters']['properties']
IMAGE_PLAN = {'recipe':'product_diagram', 'objective':'Diagrama de las partes del producto',
              'sourceMode':'uony_concept'}


def _prepare(args):
    """prepare_creative_plan en memoria, como la llama el modelo: el resultado y lo que queda preparado."""
    tools=CreativeTools(None,None,'thread','request',None,AUDITED_PROJECT)
    return tools.call('prepare_creative_plan',args),tools


def test_recipe_contract_keeps_the_image_rules_and_retires_every_video_recipe():
    assert 'imagen-4.0-fast-generate-001' not in {item[1] for item in RECIPES.values()}
    assert VIDEO_RECIPES and not set(VIDEO_RECIPES) & set(PLAN_PROPERTIES['recipe']['enum'])
    for recipe in VIDEO_RECIPES:
        for brief in ({'audience':'Compradores nuevos','offer':'Demostración del producto'},
                      {'sourceMode':'uony_concept'}):
            result,tools=_prepare({'recipe':recipe,'objective':'Mostrar el uso del producto',**brief})
            assert result['error']=='video_not_planned' and tools.prepared is None
            assert 'prepare_text_video' in result['message'] and 'USD' not in result['message']
    with pytest.raises(ValidationError):
        PlanInput.model_validate({'recipe':'product_offer',
            'objective':'Anuncio de un artículo para el hogar',
            'sourceMode':'uony_concept'})


def test_duration_is_no_longer_planned_even_when_the_customer_asks_for_it():
    assert 'durationSeconds' not in PLAN_PROPERTIES
    video,tools=_prepare({'recipe':'cinematic_video','objective':'Una calle nocturna bajo la lluvia',
                          'sourceMode':'uony_concept','durationSeconds':15})
    assert video['error']=='video_not_planned' and tools.prepared is None
    image,tools=_prepare({**IMAGE_PLAN,'durationSeconds':15})
    assert image['error']=='invalid_tool' and tools.prepared is None


def test_model_choice_is_no_longer_planned_for_any_engine():
    assert 'modelChoice' not in PLAN_PROPERTIES
    assert VIDEO_MODELS
    for model in VIDEO_MODELS:
        video,tools=_prepare({'recipe':'cinematic_video','objective':'Ciudad bajo la lluvia nocturna',
                              'sourceMode':'uony_concept','modelChoice':model})
        assert video['error']=='video_not_planned' and tools.prepared is None
        image,tools=_prepare({**IMAGE_PLAN,'modelChoice':model})
        assert image['error']=='invalid_tool' and tools.prepared is None


def test_the_turn_no_longer_offers_the_video_model_form_nor_references():
    assert 'referenceNeeds' not in PLAN_PROPERTIES
    references=[{'role':'product','kind':'image','description':'Foto frontal del producto'}]
    video,tools=_prepare({'recipe':'reference_video','objective':'Mantener el producto reconocible',
                          'sourceMode':'provided','referenceNeeds':references})
    # Sin plan preparado no hay nada que guardar: finish() no tiene plan del que sacar el formulario del modelo.
    assert video['error']=='video_not_planned' and tools.commit(None,None) is None
    image,tools=_prepare({**IMAGE_PLAN,'referenceNeeds':references})
    assert image['error']=='invalid_tool' and tools.prepared is None
    # Lo único que aún se planifica, la imagen, no pregunta por el modelo de vídeo.
    prepared,tools=_prepare(IMAGE_PLAN)
    assert prepared['prepared'] is True
    plan={'recipe':IMAGE_PLAN['recipe'],'model':prepared['model'],'plan':tools.prepared,'productBound':False}
    assert model_choice_form(plan) is None and '¿Con qué modelo' not in response(plan)
