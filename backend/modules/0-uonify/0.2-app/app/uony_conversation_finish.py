"""Cierre de un turno de conversación: aplica lo preparado y guarda la respuesta, bajo el lease del turno.

Salió de uony_conversation_worker.py el 01-12-2026 (regla de 500 líneas) para el paso 5 del vídeo desde texto:
es el mismo código, más la tarjeta del Estudio. Todo ocurre en UNA transacción, tras volver a validar el lease,
la identidad y la cuenta: si algo falla, no queda nada escrito y el worker cierra el turno con su error.

Vídeo desde texto (dueño, 28-11-2026): si Uony preparó un vídeo (prepare_text_video), aquí se cotiza en el hilo
Estudio dedicado (creative_text_video_tool.commit), se guarda la tarjeta «Para crear» en uony_requests.estudio_card
(migración 148) y la respuesta del turno es el texto del servidor, nunca la del modelo. Nada aquí autoriza ni
confirma un gasto: eso es el clic del cliente en «Crear».
"""
from uuid import UUID

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .products import find
from .product_memory import project as product_memory
from .uony_assignments import _assignment
from .uony_call_policy import typed_reason
from .uony_conversation_queue import safe_usage
from .uony_drive_scope import settle_turn
from .uony_erp_focus import validate_erp_result
from .uony_read_intent import counted
from .uony_semantic_worker import validate_drive_result
from .uony_voice_truth import accurate_voice_reply
from .uony_listing_text import clean_listing
from .uony_skills import record_uses


def finish(worker, job, body, context, reply, usage, agent_model=None, agent_effort=None, *, voice_model,
           voice=False):
    from .product_guide import finalise_tools, introduction
    from .product_proposals import prepare as prepare_product_proposal
    usage={**(usage or {}),**counted(context)}  # Plan B's calls, in the job's usage.
    with worker.database.connect() as c:
        user,_,_,status=worker.validate(c,job,body)
        # Only a turn actually answered by the conversational agent is relabeled
        # to the capable model it ran on. Fixed-instruction Drive turns and
        # recovery/direct replies keep the model resolved at enqueue, because the
        # agent never generated for them.
        if agent_model:
            # Se guarda el modelo de Google que respondió DE VERDAD (calidad o «Avanzado» ya
            # traducidos por model_catalog), y «por voz» solo si el turno vino de la voz.
            from .model_catalog import live_id
            from .model_naming import display_name
            relay=(usage or {}).get('relayModel')
            chosen=display_name(live_id(agent_model))
            agent_model=relay if isinstance(relay,str) and relay else live_id(agent_model)
            reason=('El agente de Uony respondió por voz con el modelo rápido.' if voice
                    else f'El agente de Uony respondió con {display_name(agent_model)} porque '
                         f'{chosen} falló o no empezó a responder a tiempo.' if relay
                    else f'El agente de Uony respondió con {display_name(agent_model)}.')
            c.execute('''UPDATE uony_requests SET model=%s,effort=%s,selection_reason=%s
                WHERE user_id=%s AND request_id=%s''',(agent_model,agent_effort,reason,user['id'],job['request_id']))
        validate_drive_result(worker,c,user,job,context)
        validate_erp_result(c,user,context)  # C4: la huella del ERP del turno, como la de Drive.
        if context.assignment_action_conflict:
            raise HTTPException(409,detail={'error':'assignment_action_conflict',
                'message':'Uony ha mezclado un encargo nuevo con otra acción. No se ha aplicado ningún cambio; vuelve a indicar cuál quieres iniciar.'})
        if context.get('productMemory') and product_memory(c,user,body.threadId)!=context['productMemory']:
            raise HTTPException(409,detail={'error':'product_memory_conflict',
                'message':'La ficha cambió mientras Uony respondía. Consulta su estado actual.'})
        assignment_result=context.assignment.commit(c,user)
        creative_plan=context.creative.commit(c,user)
        # Vídeo desde texto: la cotización del propio servidor, con el issue_request_id estable del turno. Acceso
        # directo (BusinessTools siempre lo tiene): si el atributo cambia, el turno falla con ruido, no sin tarjeta.
        text_video=context.text_video.commit(c,settings=worker.settings,user=user,request_id=job['request_id'])
        # Imagen (paso 1, 10-12): igual que el vídeo. BusinessTools solo deja preparar una de las dos por mensaje.
        text_video=text_video or context.text_image.commit(c,settings=worker.settings,user=user,
                                                           request_id=job['request_id'])
        # Voz en off y música (paso 2, 10-12): igual. Solo una pieza preparada por mensaje.
        text_video=text_video or context.voiceover.commit(c,settings=worker.settings,user=user,
                                                          request_id=job['request_id'])
        text_video=text_video or context.music.commit(c,settings=worker.settings,user=user,
                                                      request_id=job['request_id'])
        # Vídeo de un plano desde su imagen de partida (piloto automático, 10-12): igual.
        text_video=text_video or context.shot_video.commit(c,settings=worker.settings,user=user,
                                                           request_id=job['request_id'])
        # Versiones x1-x4 (boceto v3, 12-12): la misma imagen o vídeo cotizado otra vez por cada versión elegida.
        if text_video is not None and hasattr(context,'next_piece'):
            from .creative_estudio_variants import with_variants
            chosen=context.next_piece()
            text_video,variants=with_variants(context,text_video,count=getattr(chosen,'count',1),
                commit=lambda tool,variant:tool.commit(c,settings=worker.settings,user=user,request_id=variant))
            if variants:
                from .creative_estudio_variants import save_variants
                save_variants(c,user['id'],text_video.card['quoteId'],variants)
        # Montaje de las piezas listas (11-12): tarjeta «Para montar», sin coste; arranca con el clic «Montar».
        text_video=text_video or context.montage.commit(c,settings=worker.settings,user=user,
                                                        request_id=job['request_id'])
        # Proyectos con escenas (11-12): guarda el proyecto o sus cambios y enlaza la pieza del turno a su escena.
        projects=getattr(context,'estudio_projects',None)
        if projects is not None:
            kind=('video' if context.text_video.prepared or context.shot_video.prepared else
                  'imagen' if context.text_image.prepared else 'voz' if context.voiceover.prepared else
                  'musica' if context.music.prepared else None)
            card=text_video.card if text_video and kind else None
            projects.commit(c,user,piece_kind=kind,quote_id=card.get('quoteId') if isinstance(card,dict) else None)
        # A model-produced create/update is only a proposal. A separate
        # owner-bound typed decision may apply it after customer review.
        proposal=prepare_product_proposal(c,user,body.threadId,body.requestId,context.pending)
        changes=[]
        product_intake=context.intake.commit(c,user)
        if product_intake and context.get('assignmentFocus'):
            assignment=_assignment(c,user,UUID(context['assignmentFocus']['id']))
            intake_id=UUID(product_intake['id'])
            if assignment['intake_id'] and assignment['intake_id']!=intake_id:
                raise HTTPException(409,detail={'error':'assignment_product_conflict',
                    'message':'La selección de materiales corresponde a otro encargo.'})
            if not assignment['intake_id']:
                c.execute('''UPDATE uony_assignments SET intake_id=%s,version=version+1,
                    updated_at=now() WHERE user_id=%s AND id=%s AND google_subject=%s
                    AND intake_id IS NULL''', (intake_id,user['id'],assignment['id'],
                                            user['google_subject']))
        product_link=context.product_link.commit(c,user)
        actions=context.connection_actions.present()
        material_analysis=None
        if context.materials.sku:
            product=find(c,user,context.materials.sku)
            material_analysis={'sku':product['sku'],'revision':product['revision']}
        form=None if assignment_result or proposal or material_analysis or product_intake or product_link else finalise_tools(
            context,c,user,changes,body.requestId,requirements=worker.requirements)
        if form:reply=introduction(form)
        elif proposal:
            verb='crear' if proposal['action']=='create' else 'editar'
            reply=f"He preparado una propuesta para {verb} {proposal['targetSku']}. La ficha sigue sin cambios; revísala y confirma la acción para guardarla."
        elif context.guide_sku and worker.requirements is not None:
            evaluation=worker.requirements.get_for(c,user,context.guide_sku)['evaluation']
            reply=('Los datos necesarios están completos según los requisitos consultados. La ficha está guardada.'
                if evaluation['state']=='locally_valid' else
                'La ficha está guardada. Hay requisitos de Amazon que todavía necesitan comprobarse; tus datos se conservan.')
        elif not material_analysis and not product_intake:
            form=context.conversation_forms.present()
        if product_intake:reply='Elige la carpeta con los materiales de tu producto. Primero identificaremos la carpeta y te propondremos un nombre; el análisis solo empieza cuando tú lo indiques.'
        if product_link:reply=f"Continuaremos con {product_link['name']}. Consultaré los datos guardados de esta ficha sin volver a pedir los ya confirmados."
        if material_analysis:reply='Elige la carpeta de Drive que contiene los recursos de este producto. Al pulsar Analizar, Uony utilizará los datos de tus archivos para preparar la ficha y te preguntará solo lo que falte para Amazon.'
        if context.incidents.result:reply,form=context.incidents.result
        if assignment_result:
            if assignment_result.get('ambiguous'):
                reply='¿Quieres continuar el encargo que ya tienes guardado o iniciar otro producto distinto?'
            elif assignment_result['created']:
                source=context.assignment.prepared['startingPoint']
                next_question={
                    'unknown':'¿Tienes fotos o documentos del producto, o partimos de cero?',
                    'materials':'Podemos elegir la carpeta de Drive cuando quieras. ¿La tienes preparada?',
                    'from_scratch':'¿Qué producto vamos a preparar?',
                }[source]
                reply=f"He guardado el encargo «{assignment_result['label']}». {next_question}"
            else:
                reply=f"Ese encargo ya estaba guardado como «{assignment_result['label']}». Continuamos con él."
        if context.assignment.rejected:
            reply='¿Quieres que guardemos ahora un encargo nuevo para preparar un producto en Amazon?'
        if creative_plan:
            from .creative_planning import response as creative_response, model_choice_form
            choice_form=model_choice_form(creative_plan) if not form else None
            if choice_form:
                result=context.conversation_forms.ask(choice_form)
                if result.get('prepared'):
                    form=context.conversation_forms.present()
            reply=creative_response(creative_plan,
                                    model_question_visible=not bool(choice_form and form))
        if context.creative_preparation_requested:
            from .creative_preparation_reply import preparation_reply
            from .creative_preparation_service import get_creative_preparation
            # This owner transaction holds the live job lease. Re-read even
            # when the model read earlier; a same-turn plan now exists here.
            preparation=get_creative_preparation(c,user,body.threadId)
            if creative_plan and (not preparation or preparation['planId']!=creative_plan['id']):
                raise HTTPException(409,detail={'error':'creative_plan_conflict',
                    'message':'El plan creativo cambió antes de responder. Consulta su estado actual.'})
            summary=preparation_reply(preparation,ask_next=not bool(form))
            has_effect=bool(creative_plan or assignment_result or proposal or product_intake or
                product_link or material_analysis or context.guide_sku or context.incidents.result or form)
            reply=f'{reply}\n\n{summary}' if has_effect else summary
        if text_video:  # El texto del servidor (la escena, 8 s, el formato y el precio), nunca el del modelo.
            reply=text_video.reply
        if worker.requirements is not None and form and form.get('context',{}).get('kind')=='product_guide' and form['context'].get('step')=='reasoning':
            followup=worker.requirements.get_for(c,user,form['context']['sku'])['evaluation'].get('connectionActions',[])
            actions=list({action['provider']:action for action in actions+followup}.values())
        drive=getattr(context,'drive_read',None)
        reply=accurate_voice_reply(clean_listing(reply),status['liveVoice'])
        estudio_card=text_video.card if text_video else None
        c.execute("""UPDATE uony_requests SET status='success',reply=%s,usage=%s,
            product_changes=%s,connection_actions=%s,conversation_form=%s,
            material_analysis=%s,product_intake=%s,product_proposal=%s,estudio_card=%s
            WHERE user_id=%s AND request_id=%s""",
            (reply,Jsonb(safe_usage(usage)),Jsonb(changes),Jsonb(actions),Jsonb(form) if form else None,
             Jsonb(material_analysis) if material_analysis else None,
             Jsonb(product_intake) if product_intake else None,
             Jsonb(proposal) if proposal else None,
             Jsonb(estudio_card) if estudio_card else None,job['user_id'],job['request_id']))
        approval=getattr(context,'estudio_approval',None)  # Aprobar por chat (17-12): las tarjetas que se ponen en marcha.
        if approval is not None and approval.approved:
            from .creative_estudio_chat_approval import save as save_approval
            save_approval(c,user['id'],job['request_id'],body.threadId,approval.approved)
        skills=getattr(context,'skills',None)  # Skills (17-12): las usadas en el turno, para «Skill: …» y el hilo.
        if skills is not None and skills.used:
            record_uses(c,user['id'],job['request_id'],body.threadId,skills.used)
        settle_turn(c,user['id'],job['request_id'],drive,reply)  # Lote 5: the offer, if the reply names it.
        # Lote 8, 1b: closed with its card after a failed last call; that call stays uncertain.
        card_failure=getattr(context,'closed_with_card',None)
        if card_failure:usage,_=worker.queue.settled_usage(c,job,usage)
        worker.queue.terminal(c,job,'success',usage=usage,
            provider_code=card_failure and typed_reason(f'closed_with_card:{card_failure}'[:40]))
