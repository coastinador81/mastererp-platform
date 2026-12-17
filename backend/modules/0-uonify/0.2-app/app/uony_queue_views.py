"""Lo que la API enseña de una petición durable: estado, progreso, respuesta e historial reciente.

Salió de uony_conversation_queue.py el 01-12-2026 (regla de 500 líneas) con el paso 5 del vídeo desde texto, que
añade a la respuesta del turno la tarjeta del Estudio (estudioCard, columna estudio_card de la migración 148).
"""
from .uony_assignment_tool import created_focus
from .uony_queue_messages import UNCONFIRMED_ACCESS, error, failure_card, failure_message
from .uony_semantic_failure import saved_semantic_failure


class QueueViews:
    @staticmethod
    def pending(request_id, thread_id, status):
        return {'requestId':str(request_id),'threadId':thread_id,'status':status,
                'pollUrl':f'/api/uony/requests/{request_id}'}

    @staticmethod
    def progress(row):
        def millis(start, end):
            if start is None or end is None:
                return None
            return max(0, round((end-start).total_seconds()*1000))
        pairs={'queueMs':('created_at','first_claimed_at'),
               'preparationMs':('last_claimed_at','provider_started_at'),
               'googleMs':('provider_started_at','provider_returned_at'),
               'checkingMs':('provider_returned_at','finished_at'),
               'totalMs':('created_at','finished_at')}
        timings={name:value for name,(start,end) in pairs.items()
                 if (value:=millis(row[start],row[end])) is not None}
        result={'stage':row['progress_stage'],'seq':row['progress_seq'],
                'timingsMs':timings}
        if row['status']=='running' and row['provisional_text']:
            result['provisional']={'text':row['provisional_text'],
                                   'seq':row['provisional_seq'],'tentative':True}
        return result

    @staticmethod
    def response(row):
        return {'reply':row['reply'],'model':row['model'],'effort':row['effort'],
            'selectionReason':row['selection_reason'],'productChanges':row['product_changes'],
            'connectionActions':row['connection_actions'],'conversationForm':row['conversation_form'],
            **({'productProposal':row['product_proposal']} if row['product_proposal'] else {}),
            **({'materialAnalysis':row['material_analysis']} if row['material_analysis'] else {}),
            **({'productIntake':row['product_intake']} if row['product_intake'] else {}),
            # Paso 5 del vídeo desde texto (migración 148): la tarjeta «Para crear» que guardó el servidor.
            **({'estudioCard':row['estudio_card']} if row['estudio_card'] else {})}

    @staticmethod
    def visible(c, user, request_id):
        return c.execute("""SELECT j.*,r.prompt,r.reply,r.model,r.effort,r.selection_reason,
            r.product_changes,r.connection_actions,r.conversation_form,r.material_analysis,
            r.product_proposal,r.estudio_card,
            r.product_intake,r.usage AS request_usage,r.error_code AS request_error,
            h.turn_id AS source_live_turn_id,h.session_id AS source_live_session_id
            FROM uony_conversation_jobs j JOIN uony_requests r
            ON r.user_id=j.user_id AND r.request_id=j.request_id
            LEFT JOIN uony_live_handoffs h
            ON h.user_id=j.user_id AND h.request_id=j.request_id
            JOIN uony_threads t ON t.user_id=j.user_id AND t.id=j.thread_id
            WHERE j.user_id=%s AND j.request_id=%s AND j.google_subject=%s
            AND t.deleted_at IS NULL""",
            (user['id'],request_id,user['google_subject'])).fetchone()

    def inspect(self, c, user, request_id):
        row = self.visible(c, user, request_id)
        if not row:
            raise error('request_not_found', 'No se encuentra esta petición en tu cuenta.', 404)
        result = self.pending(row['request_id'],row['thread_id'],row['status'])
        from .uony_semantic_recovery_store import metadata
        recovery = metadata(c, user, request_id)
        if recovery is not None:
            result['semanticRecovery'] = recovery
        if row['source_live_turn_id']:
            result['sourceLiveTurnId']=str(row['source_live_turn_id'])
            result['sourceLiveSessionId']=str(row['source_live_session_id'])
        result['progress']=self.progress(row)
        if row['status']=='success':
            result['response']=self.response(row)
            from .uony_skills import uses_by_request  # «Skill: …» bajo la respuesta (17-12).
            skills=uses_by_request(c,user['id'],[row['request_id']]).get(str(row['request_id']))
            if skills: result['response']['skills']=skills
            from .creative_estudio_chat_approval import approval_of  # Aprobar por chat (17-12).
            approval=approval_of(c,user['id'],row['request_id'])
            if approval: result['response']['estudioApproval']=approval
            focus=created_focus(c,user,row['request_id'],row['thread_id'])
            if focus: result['response']['createdAssignmentFocus']=focus
        elif row['status'] in ('error','unknown','cancelled'):
            code = row['error_code'] or 'google_unavailable'
            provider_code = row['provider_error_code']
            from .uony_written_failure import released_unknown_text  # Local: it imports this module.
            released = released_unknown_text(row['status'], row['engine'], code, row['acknowledged_at'],
                                             row['source_live_turn_id'], provider_code)
            result['error']={'code':code,'message':released or failure_message(code,provider_code)}
            failure = saved_semantic_failure(row['request_usage'])
            if failure is not None and row['source_live_turn_id']:
                result['semanticFailure'] = {**failure,
                    'threadId': row['thread_id'], 'requestId': str(row['request_id']),
                    'turnId': str(row['source_live_turn_id'])}
                result['error'].update(code=failure['code'], message=failure['message'])
            if code=='consumption_unknown' and not released and provider_code in ('reauthorize','permission_denied'):
                result['error']['message']+=UNCONFIRMED_ACCESS
            card=failure_card(result['error']['code'],provider_code)
            if card:
                result['connectionActions']=card
                result['error']['connectionActions']=result['connectionActions']
        return result

    def recent(self, c, user):
        rows=c.execute("""SELECT j.request_id FROM uony_conversation_jobs j
            JOIN uony_threads t ON t.user_id=j.user_id AND t.id=j.thread_id
            WHERE j.user_id=%s AND j.google_subject=%s AND t.deleted_at IS NULL
            AND (j.created_at>now()-interval '7 days' OR j.status IN ('queued','running'))
            ORDER BY CASE WHEN j.status IN ('queued','running') THEN 0 ELSE 1 END,
                j.created_at DESC LIMIT 50""",
            (user['id'],user['google_subject'])).fetchall()
        result=[]
        for item in rows:
            row=self.visible(c,user,item['request_id'])
            if row:
                result.append({**self.inspect(c,user,item['request_id']),
                    'text':row['prompt'],'model':row['model'],'effort':row['effort'],
                    'createdAt':row['created_at'].isoformat()})
        return {'requests':result}

    def unresolved(self, c, user, after=None):
        cursor=None
        if after:
            cursor=c.execute("""SELECT created_at,request_id FROM uony_conversation_jobs
                WHERE user_id=%s AND google_subject=%s AND request_id=%s
                AND status='unknown' AND acknowledged_at IS NULL""",
                (user['id'],user['google_subject'],after)).fetchone()
            if not cursor:
                raise error('invalid_cursor','La página de peticiones inciertas ya no está disponible.',400)
        rows=c.execute("""SELECT j.request_id,j.created_at FROM uony_conversation_jobs j
            JOIN uony_threads t ON t.user_id=j.user_id AND t.id=j.thread_id
            WHERE j.user_id=%s AND j.google_subject=%s AND j.status='unknown'
            AND j.acknowledged_at IS NULL AND t.deleted_at IS NULL
            AND (%s::timestamptz IS NULL OR (j.created_at,j.request_id)<(%s::timestamptz,%s::uuid))
            ORDER BY j.created_at DESC,j.request_id DESC LIMIT 101""",
            (user['id'],user['google_subject'],cursor['created_at'] if cursor else None,
             cursor['created_at'] if cursor else None,cursor['request_id'] if cursor else None)).fetchall()
        page=rows[:100]
        requests=[]
        for item in page:
            row=self.visible(c,user,item['request_id'])
            if row:
                requests.append({**self.inspect(c,user,item['request_id']),
                    'text':row['prompt'],'model':row['model'],'effort':row['effort'],
                    'createdAt':row['created_at'].isoformat()})
        return {'requests':requests,'nextCursor':str(page[-1]['request_id']) if len(rows)>100 else None}
