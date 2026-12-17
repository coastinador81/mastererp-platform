"""Uony solo puede consultar la escena autorizada o pedir una vista previa acotada."""
import logging
import json
import re
import unicodedata
from time import perf_counter
from uuid import uuid5
from fastapi import HTTPException
from .product_tools import ProductTools,DECLARATIONS as PRODUCT_DECLARATIONS
from .connection_tools import ConnectionActions, DECLARATIONS as CONNECTION_DECLARATIONS
from .conversation_forms import ConversationForms, DECLARATIONS as FORM_DECLARATIONS
from .creative_planning import CreativeTools, DECLARATIONS as CREATIVE_DECLARATIONS
from .creative_preparation_tools import CreativePreparationTools, DECLARATIONS as PREPARATION_DECLARATIONS
from .creative_text_video_tool import (DECLARATION as TEXT_VIDEO_DECLARATION, PENDING_REPLY as TEXT_VIDEO_PENDING,
                                       READS_AFTER_VIDEO, TOOL_NAME as TEXT_VIDEO_TOOL, TextVideoTools)
from .creative_text_image_tool import (DECLARATION as TEXT_IMAGE_DECLARATION, PENDING_REPLY as TEXT_IMAGE_PENDING,
                                       TOOL_NAME as TEXT_IMAGE_TOOL, TextImageTools)
from .creative_estudio_photos import (DECLARATION as ESTUDIO_PHOTOS_DECLARATION, TOOL_NAME as ESTUDIO_PHOTOS_TOOL,
                                      ELEMENTS_DECLARATION as ESTUDIO_ELEMENTS_DECLARATION,
                                      ELEMENTS_TOOL_NAME as ESTUDIO_ELEMENTS_TOOL, EstudioPhotosTools)
from .creative_estudio_progress_tool import (DECLARATION as ESTUDIO_PROGRESS_DECLARATION, TOOL_NAME as ESTUDIO_PROGRESS_TOOL,
                                             EstudioProgressTools)
from .creative_estudio_chat_approval import (DECLARATION as CHAT_APPROVAL_DECLARATION, TOOL_NAME as CHAT_APPROVAL_TOOL,
                                             EstudioChatApproval)
from .creative_estudio_shot_video import (DECLARATION as SHOT_VIDEO_DECLARATION, PENDING_REPLY as SHOT_VIDEO_PENDING,
                                          TOOL_NAME as SHOT_VIDEO_TOOL, ShotVideoTools)
from .creative_audio_tools import (MUSIC_DECLARATION, MUSIC_PENDING, MUSIC_TOOL, VOICE_DECLARATION, VOICE_PENDING,
                                   VOICE_TOOL, MusicTools, VoiceoverTools)
from .creative_estudio_montage_tool import (DECLARATION as MONTAGE_DECLARATION, PENDING_REPLY as MONTAGE_PENDING,
                                            TOOL_NAME as MONTAGE_TOOL, MontageTools)
from .creative_estudio_project_tool import (DECLARATIONS as ESTUDIO_PROJECT_DECLARATIONS, NAMES as ESTUDIO_PROJECT_TOOLS,
                                            USE_TOOL as ESTUDIO_SCENE_TOOL, EstudioProjectTools, pop_scene,
                                            with_scene_params)
from .products import find, fail
from .product_guide import DECLARATION as GUIDE_DECLARATION
from .incident_guide import IncidentTools, DECLARATIONS as INCIDENT_DECLARATIONS
from .product_materials_guide import MaterialTools, DECLARATIONS as MATERIAL_DECLARATIONS
from .product_intake import IntakeTools, DECLARATION as INTAKE_DECLARATION
from .product_memory import ProductLinkTools, LINK_DECLARATION
from .uony_assignment_tool import AssignmentTools, DECLARATION as ASSIGNMENT_DECLARATION
from .uony_skill_tool import SkillTools, DECLARATION as SKILL_DECLARATION, TOOL_NAME as SKILL_TOOL
from .uony_model_choice_tool import ModelChoiceTools, DECLARATION as MODEL_CHOICE_DECLARATION, TOOL_NAME as MODEL_CHOICE_TOOL
from .drive_read_tools import DriveReadTools, DRIVE_READ_DECLARATIONS, DRIVE_READ_NAMES
from .finance_read_tools import FinanceReadTools, FINANCE_READ_DECLARATIONS, FINANCE_READ_NAMES
from .blender_metrics import record
from .creative_estudio_next_piece import apply_next_piece, kind_mismatch, load_next_piece
from . import blender_store as store

# Piezas del Estudio que Uony prepara en el chat escrito (cotización en finish()): herramienta →
# (atributo, respuesta provisional, error y mensaje si queda otra herramienta pendiente).
ESTUDIO_PIECES={
    TEXT_VIDEO_TOOL:('text_video',TEXT_VIDEO_PENDING,'video_pending','Presenta primero el vídeo preparado.'),
    TEXT_IMAGE_TOOL:('text_image',TEXT_IMAGE_PENDING,'image_pending','Presenta primero la imagen preparada.'),
    VOICE_TOOL:('voiceover',VOICE_PENDING,'voiceover_pending','Presenta primero la voz en off preparada.'),
    MUSIC_TOOL:('music',MUSIC_PENDING,'music_pending','Presenta primero la música preparada.'),
    SHOT_VIDEO_TOOL:('shot_video',SHOT_VIDEO_PENDING,'shot_pending','Presenta primero el vídeo del plano preparado.'),
    MONTAGE_TOOL:('montage',MONTAGE_PENDING,'montage_pending','Presenta primero el montaje preparado.'),
}

DECLARATIONS=[
 {'name':'get_blender_status','description':'Consulta el estado real del Blender local vinculado y su último trabajo. Una escena guardada puede ser anterior; mira status y lastSeenAt.','parameters':{'type':'OBJECT','properties':{}}},
 {'name':'inspect_blender_scene','description':'Solicita leer la escena actual de Blender local cuando el usuario lo pide. Devuelve un trabajo en cola; no afirmes que ha terminado. No modifica ni guarda archivos.','parameters':{'type':'OBJECT','properties':{}}},
 {'name':'render_blender_preview','description':'Solicita una vista previa pequeña de la escena local cuando el usuario pide verla. Solo encola; no confirma resultado ni genera un modelo nuevo. No modifica ni guarda el archivo de trabajo.','parameters':{'type':'OBJECT','properties':{}}},
]


def form_requested(user_text):
    """Only this customer's current request can opt into a model-made form."""
    if not isinstance(user_text, str) or not user_text.strip():
        return False
    text = re.sub(r'```.*?```|«[^»]*»|"[^"]*"|`[^`]*`', ' ', user_text, flags=re.S)
    text = ''.join(char for char in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(char))
    if 'formulario' not in text:
        return False
    for clause in re.split(r'[.!?;\n]|\bpero\b', text):
        if not re.search(r'\bformulario\b', clause):
            continue
        if re.search(r'\b(?:no|nunca|sin)\b.{0,65}\bformulario\b', clause):
            continue
        if re.search(r'\b(?:quiero|prefiero|necesito)\b(?!\s+(?:saber|preguntar|consultar|que me digas))[^.!?]{0,65}\bformulario\b', clause):
            return True
        if re.search(r'\b(?:hazme|preparame|crea|muestrame|muestra|abre|ponme|pon|usa|utiliza|rellenar|rellena)\b.{0,65}\bformulario\b', clause):
            return True
        if re.search(r'\b(?:puedes|podrias)\b.{0,25}\b(?:abrir|mostrar|preparar|crear|poner|usar|hacer|rellenar)\b.{0,65}\bformulario\b', clause):
            return True
    return False


class BusinessTools(ProductTools):
    declarations=PRODUCT_DECLARATIONS+DECLARATIONS+CONNECTION_DECLARATIONS+FORM_DECLARATIONS+CREATIVE_DECLARATIONS+PREPARATION_DECLARATIONS+[TEXT_VIDEO_DECLARATION,with_scene_params(TEXT_IMAGE_DECLARATION),VOICE_DECLARATION,MUSIC_DECLARATION,ESTUDIO_PROGRESS_DECLARATION,CHAT_APPROVAL_DECLARATION,ESTUDIO_PHOTOS_DECLARATION,ESTUDIO_ELEMENTS_DECLARATION,with_scene_params(SHOT_VIDEO_DECLARATION),MONTAGE_DECLARATION,GUIDE_DECLARATION,INTAKE_DECLARATION,LINK_DECLARATION,ASSIGNMENT_DECLARATION,MODEL_CHOICE_DECLARATION,SKILL_DECLARATION]+ESTUDIO_PROJECT_DECLARATIONS+INCIDENT_DECLARATIONS+MATERIAL_DECLARATIONS+DRIVE_READ_DECLARATIONS+FINANCE_READ_DECLARATIONS

    def __init__(self,status,database,user,active,request_id,incidents=None,materials=None,thread_id=None,user_text=''):
        super().__init__(status,database,user,active)
        self.request_id=request_id
        # Lote 6 (A6, owner: «Por su cuenta, cuando ayude»): in writing the model offers
        # a form on its own when it saves the customer work; the output guard
        # (uony_form_guard) still forbids promising one it does not show. A spoken
        # job keeps the transcript's explicit opt-in until F1 (spoken_forms).
        self.form_requested=True
        self.declarations=[*type(self).declarations]
        self.guide_sku=None
        self.guide_mode_choice=False
        self.intake=IntakeTools(database,user,thread_id,request_id)
        self.assignment=AssignmentTools(database,user,thread_id,request_id,user_text)
        self.assignment_action_conflict=False
        self.product_link=ProductLinkTools(database,user,thread_id,user_text)
        self.connection_actions=ConnectionActions(status)
        self.conversation_forms=ConversationForms(request_id)
        self.creative=CreativeTools(database,user,thread_id,request_id,active,status.get('projectId'))
        self.creative_preparation=CreativePreparationTools(database,user,thread_id)
        self.creative_preparation_requested=False
        # Vídeo desde texto (paso 5, 28-11): cerrado hasta que el worker lo habilita en un turno escrito.
        self.text_video=TextVideoTools(thread_id)
        # Imagen con Nano Banana (paso 1, 10-12): mismas reglas que el vídeo desde texto.
        self.text_image=TextImageTools(thread_id)
        # Voz en off y música (paso 2, 10-12): mismas reglas.
        self.voiceover=VoiceoverTools(thread_id)
        self.music=MusicTools(thread_id)
        self.shot_video=ShotVideoTools(thread_id)  # Vídeo de un plano desde su imagen (10-12).
        self.montage=MontageTools(thread_id)  # Montaje de las piezas listas, sin coste (11-12).
        # Piloto automático (10-12): Uony lee en qué punto están las piezas del hilo. Solo lectura.
        self.estudio_progress=EstudioProgressTools(database,user,thread_id)
        # Aprobar por chat (17-12): un «sí» al precio pone en marcha las tarjetas, como su «Crear».
        self.estudio_approval=EstudioChatApproval(database,user,thread_id)
        self.estudio_projects=EstudioProjectTools(database,user,thread_id)  # Proyectos con escenas (11-12).
        self.estudio_photos=EstudioPhotosTools(database,user)  # Fotos del cliente como referencia (11-12).
        self.model_choice=ModelChoiceTools(database,user)  # Cambiar la IA desde el chat (11-12).
        self.skills=SkillTools(user)  # Skills (17-12): el worker las carga en un turno escrito.
        # Texto fijo que cierra el turno sin otra llamada al modelo (ADK y clásico); finish() pone el definitivo.
        self.final_reply=None
        self.incidents=IncidentTools(incidents,user['id'],request_id)
        self.materials=MaterialTools(materials,database,user)
        self.drive_read=DriveReadTools(materials)
        self.finance_read=FinanceReadTools(database,user['id'],thread_id)  # Sin credencial hasta attach_erp (worker).

    def next_piece(self):
        if not hasattr(self,'_next_piece'):
            try:
                with self.database.connect() as c:
                    self._next_piece=load_next_piece(c,self.user['id'])
            except Exception:  # Sin ajustes legibles manda lo que pida el cliente en el chat.
                self._next_piece=None
        return self._next_piece

    def estudio_piece(self,name):
        return getattr(self,ESTUDIO_PIECES[name][0])

    def spoken_forms(self,user_text):
        """A spoken job keeps the transcript's explicit form opt-in until F1."""
        self.form_requested=form_requested(user_text)
        if not self.form_requested:
            self.declarations=[item for item in self.declarations if item['name']!='ask_user']

    def will_show_product_guide(self):
        return bool(self.intake.prepared or self.product_link.prepared or self.materials.sku or self.incidents.result or self.guide_sku)

    @staticmethod
    def same_sku(left,right):
        return (isinstance(left,str) and isinstance(right,str) and
                left.strip().casefold()==right.strip().casefold())

    def call(self,name,args):
        if name in DRIVE_READ_NAMES:
            return self.drive_read.call(name,args)
        if name==ESTUDIO_PROGRESS_TOOL:  # Solo lectura, como Drive: no prepara ninguna acción.
            return self.estudio_progress.call(args)
        if name==CHAT_APPROVAL_TOOL:  # Solo lee y anota; finish() lo guarda y el navegador del cliente hace «Crear».
            return self.estudio_approval.call(args)
        if name in ESTUDIO_PROJECT_TOOLS:  # Proyectos con escenas: validan o leen; escriben en finish() sin coste.
            return self.estudio_projects.call(name,args)
        if name==SKILL_TOOL:  # Solo lee las instrucciones de una skill del cliente (17-12).
            return self.skills.call(args)
        if name==MODEL_CHOICE_TOOL:  # Guarda la preferencia del selector; rige desde el siguiente mensaje.
            return self.model_choice.call(args)
        if name==ESTUDIO_ELEMENTS_TOOL:  # Solo lectura: los Elementos (@nombre) del cliente (11-12).
            return self.estudio_photos.call(args,ESTUDIO_ELEMENTS_TOOL)
        if name==ESTUDIO_PHOTOS_TOOL:  # Solo lectura: las fotos del cliente, numeradas.
            return self.estudio_photos.call(args)
        if name in FINANCE_READ_NAMES:  # Solo lectura, como Drive: no prepara ninguna acción.
            return self.finance_read.call(name,args)
        if name in ESTUDIO_PIECES:  # Una sola acción por mensaje, como el plan creativo.
            tool=self.estudio_piece(name)
            others=[self.estudio_piece(other) for other in ESTUDIO_PIECES if other!=name]
            if (any(other.prepared for other in others) or self.pending or self.intake.prepared or self.product_link.prepared or self.assignment.prepared or
                    self.conversation_forms.present() or self.materials.sku or self.incidents.result or
                    self.creative.prepared or self.guide_sku or self.connection_actions.present()):
                return {'error':'one_change','message':'Presenta primero la acción ya preparada.'}
            # Proyectos (11-12): la escena de la pieza, si la hay. Solo en estas dos: el brief del vídeo desde
            # texto ya tiene un campo `scene` propio.
            args,scene=pop_scene(args) if name in (TEXT_IMAGE_TOOL,SHOT_VIDEO_TOOL) else (args,None)
            if scene:
                linked=self.estudio_projects.call(ESTUDIO_SCENE_TOOL,scene)
                if linked.get('error'):
                    return linked
            # Ajustes de la próxima pieza (boceto v3): la proporción y la calidad elegidas en pantalla mandan.
            if name in (TEXT_IMAGE_TOOL,TEXT_VIDEO_TOOL,SHOT_VIDEO_TOOL):
                mismatch=kind_mismatch(name,self.next_piece(),video_tool=TEXT_VIDEO_TOOL)
                if mismatch:
                    return mismatch
                args=apply_next_piece(name,args,self.next_piece(),image_tool=TEXT_IMAGE_TOOL,video_tool=TEXT_VIDEO_TOOL,
                                      shot_tool=SHOT_VIDEO_TOOL)
                if scene:  # 17-12: la pieza de una escena, con el formato del proyecto y los segundos de la escena.
                    args={**args,'aspectRatio':linked.get('aspectRatio',args.get('aspectRatio'))}
                    if name==SHOT_VIDEO_TOOL and linked.get('durationSec'):
                        args['durationSeconds']=linked['durationSec']
            result=tool.call(args,written=not self.get('liveHandoffIntent'))
            if result.get('error'):  # 12-12: sin esto, un rechazo de la pieza no dejaba rastro en el registro.
                logging.getLogger(__name__).info('Estudio piece refused tool=%s error=%s fields=%s',name,
                                                 result.get('error'),sorted((result.get('fields') or {}).items()))
            if result.get('prepared'):
                self.final_reply=ESTUDIO_PIECES[name][1]
            return result
        for piece,(attribute,_pending,error,message) in ESTUDIO_PIECES.items():
            if getattr(self,attribute).prepared and name not in READS_AFTER_VIDEO:
                return {'error':error,'message':message}
        if name=='get_creative_preparation':
            if args != {}:
                return {'error':'invalid_tool','message':'Esta consulta no recibe argumentos.'}
            self.creative_preparation_requested=True
            if self.creative.prepared:
                # The new plan is still in memory. Reading latest() here would
                # describe the previous plan. finish() reads after its commit.
                return {'status':'pending_plan_commit',
                    'message':'El estado del nuevo plan se consultará al guardarlo. No reutilices el plan anterior ni afirmes que ya está listo.'}
            return self.creative_preparation.call(name,args)
        if name in ('prepare_creative_plan','get_creative_plan'):
            if name == 'prepare_creative_plan' and (self.pending or self.intake.prepared or
                    self.product_link.prepared or self.assignment.prepared or
                    self.conversation_forms.present() or self.materials.sku or self.incidents.result):
                return {'error':'one_change','message':'Presenta primero la acción ya preparada.'}
            return self.creative.call(name,args)
        if self.creative.prepared and name not in ('get_connection_status','get_product',
                                                   'get_product_materials','list_products'):
            return {'error':'plan_pending','message':'Presenta primero el plan creativo preparado.'}
        if self.assignment.rejected:
            return {'error':'invalid_intent',
                    'message':'Antes de guardar un encargo nuevo, aclara si quieres iniciarlo ahora.'}
        if name=='remember_assignment':
            if (self.pending or self.intake.prepared or self.product_link.prepared or self.guide_sku or
                    self.materials.sku or self.conversation_forms.present() or self.incidents.result or
                    self.connection_actions.present()):
                self.assignment_action_conflict=True
                return {'error':'operation_pending','message':'Presenta primero la acción anterior. No guardes dos objetivos en un mensaje.'}
            return self.assignment.prepare(args)
        if self.assignment.prepared:
            return {'error':'assignment_pending',
                    'message':'Presenta primero el encargo guardado. Las herramientas y materiales se preparan en otro turno.'}
        if name=='link_product_to_thread':
            if (self.pending or self.intake.prepared or self.materials.sku or self.guide_sku or
                    self.conversation_forms.present() or self.incidents.result):
                return {'error':'operation_pending','message':'Termina primero la selección o el cambio anterior.'}
            return self.product_link.prepare(args,self.reads,self.search)
        if self.product_link.prepared and name in ('show_product_intake','create_product','update_product','start_product_guide',
                'show_product_materials','ask_user',*[item['name'] for item in INCIDENT_DECLARATIONS]):
            return {'error':'link_pending','message':'Vincularemos esta ficha antes de preparar otro cambio.'}
        if name=='show_product_intake':
            linked=self.get('productMemory')
            if linked:
                sku=linked['product']['sku']
                return {'error':'product_already_identified',
                    'message':f'Este hilo ya está vinculado a {sku}. Consulta get_product_materials y usa show_product_materials para sus archivos; pide elegir otra ficha si esa no es la correcta.'}
            if self.pending or self.guide_sku or self.materials.sku or self.conversation_forms.present() or self.incidents.result:
                return {'error':'product_already_identified','message':'Ya hay una ficha identificada. Usa sus materiales o continúa esa ficha; no abras otra preparación.'}
            return self.intake.prepare(args)
        if self.intake.prepared and name in ('create_product','update_product','start_product_guide','show_product_materials','ask_user',
                                             *[item['name'] for item in INCIDENT_DECLARATIONS]):
            return {'error':'intake_pending','message':'Presenta primero la selección de materiales preparada; todavía no crees otra ficha ni pidas su nombre.'}
        if (self.incidents.result or self.conversation_forms.present()) and name in (
                'create_product','update_product','start_product_guide','show_product_materials'):
            return {'error':'one_change','message':'Ya hay otra acción preparada en esta conversación. Preséntala antes de preparar una ficha distinta.'}
        if name=='ask_user' and (self.pending or self.guide_sku or self.materials.sku or self.incidents.result):
            return {'error':'one_change','message':'Ya hay una acción preparada en este mensaje. Preséntala antes de abrir otro formulario.'}
        if name=='show_product_materials' and (self.pending or self.guide_sku):
            return {'error':'one_change','message':'Ya hay una ficha o guía preparada en este mensaje. Continúa esa acción antes de abrir la tarjeta de materiales.'}
        if self.materials.sku and name in ('create_product','update_product','start_product_guide'):
            return {'error':'one_change','message':'La tarjeta de materiales ya está preparada en este mensaje. Continúa antes de modificar o guiar una ficha.'}
        if name=='show_product_materials' and self.materials.sku:
            if not isinstance(args,dict) or set(args)!={'sku'} or not self.same_sku(self.materials.sku,args['sku']):
                return {'error':'one_change','message':'La tarjeta de materiales ya está preparada para otra ficha en este mensaje.'}
            # A repeated call keeps the originally selected target.
            args={'sku':self.materials.sku}
        if self.guide_sku and name in ('create_product','update_product') and isinstance(args,dict) and \
                isinstance(args.get('sku'),str) and not self.same_sku(self.guide_sku,args['sku']):
            return {'error':'one_change','message':'Ya hay una guía preparada para otra ficha en este mensaje.'}
        if name in {item['name'] for item in MATERIAL_DECLARATIONS}:return self.materials.call(name,args,self.pending)
        if name in {item['name'] for item in INCIDENT_DECLARATIONS}:
            if (self.pending or self.guide_sku or self.materials.sku or
                    self.conversation_forms.present() or self.incidents.result):
                return {'error':'one_change','message':'Ya hay otra tarjeta preparada en este mensaje. Preséntala antes de abrir una incidencia.'}
            return self.incidents.call(name,args)
        if name=='start_product_guide':
            try:
                if not isinstance(args,dict) or set(args)-{'sku','offerModeChoice'} or not isinstance(args.get('sku'),str) or ('offerModeChoice' in args and type(args['offerModeChoice']) is not bool):
                    fail('invalid_tool','Indica el SKU del borrador que quieres completar.')
                requested=args['sku'].strip()
                pending_sku=(self.pending['sku'] or self.pending['data']['sku']) if self.pending else None
                if pending_sku and not self.same_sku(pending_sku,requested):
                    fail('one_change','Ya hay un cambio preparado para otra ficha en este mensaje.',409)
                # Una respuesta puede contener varias llamadas secuenciales. La
                # primera elección de guía queda fijada hasta la confirmación;
                # repetirla es inocuo, cambiar de ficha o modo no lo es.
                if self.guide_sku and (not self.same_sku(self.guide_sku,requested) or
                                       self.guide_mode_choice!=args.get('offerModeChoice',False)):
                    fail('one_change','Ya hay una guía preparada en este mensaje. Continúa esa ficha antes de elegir otra.',409)
                if self.pending and self.pending['sku'] is None:
                    target=pending_sku
                else:
                    with self.database.connect() as c:
                        target=find(c,self.user,requested)['sku']
                self.guide_sku=target
                self.guide_mode_choice=args.get('offerModeChoice',False)
                return {'prepared':True,'message':'La guía continuará en esta conversación usando la ficha y sus requisitos. La elección de módulo solo se presenta cuando el cliente la pide expresamente. No necesitas llamar a ask_user ni redactar las preguntas.'}
            except HTTPException as error:return error.detail
        if name=='show_amazon_connection':return self.connection_actions.show_amazon(args)
        if name=='show_account_deletion':return self.connection_actions.show_account_deletion(args)
        if name=='show_connection':return self.connection_actions.show(args)
        if name=='ask_user':
            if not self.form_requested:
                return {'error':'form_not_requested',
                        'message':'Haz una pregunta breve en texto y espera la respuesta en el chat.'}
            return self.conversation_forms.ask(args)
        if name not in {d['name'] for d in DECLARATIONS}:return super().call(name,args)
        started=perf_counter()
        try:
            if args!={}:raise HTTPException(400,detail={'error':'invalid_tool','message':'Esta herramienta no admite argumentos.'})
            with self.database.connect() as c:
                user=c.execute('SELECT * FROM users WHERE id=%s FOR UPDATE',(self.user['id'],)).fetchone()
                product_id=find(c,user,self.active['sku'])['id'] if self.active else None
                if name=='get_blender_status':result=store.status(c,user,product_id=product_id)
                else:
                    operation='inspect_scene' if name=='inspect_blender_scene' else 'render_preview'
                    job=store.enqueue(c,user,uuid5(self.request_id,name),operation,'uony',product_id=product_id)
                    result={'job':job,'message':'Consulta get_blender_status para conocer el resultado confirmado.'}
        except HTTPException as error:result=error.detail
        record(self.database,self.user['id'],'uony_tool:'+name,len(json.dumps(args).encode()),
               len(json.dumps(result,default=str).encode()),round((perf_counter()-started)*1000))
        return result
