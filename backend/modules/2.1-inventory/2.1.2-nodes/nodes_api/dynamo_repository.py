"""Company-scoped operational node administration for Standard storage."""
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4
from standard_serverless.commands import Command
from standard_serverless.store import Mutation, StorageConflict
from tenant_security.http import HttpError

TABLE = 'operaciones.nodos'
BRANCHES = 'organizacion.branches'
FIELDS = {'accepts_orders':'acepta_pedidos','coverage_radius_km':'radio_cobertura_km',
          'daily_capacity':'capacidad_diaria','minimum_order':'pedido_minimo','delivery_fee':'tarifa_entrega',
          'opening_time':'apertura','closing_time':'cierre','location':'ubicacion','configuration':'configuracion'}


class DynamoNodesRepository:
    def __init__(self, context, sort_key):
        self.context, self.storage, self.sort_key = context, context.storage, sort_key

    def authorize(self, company, write=False, node=None):
        if str(company) != self.storage.scope.company_id:
            raise PermissionError('Node outside company binding')
        self.context.require('erp.operations','operations.nodes.write' if write else 'operations.nodes.read',node)

    def row(self, identifier):
        row=self.storage.get(TABLE,{'id':str(identifier)})
        if row is None:
            raise HttpError(404,'Node not found',code='not_found')
        return row

    def view(self, row):
        branch=self.storage.get(BRANCHES,{'id':row['id']})
        if branch is None:
            raise StorageConflict('Node branch missing')
        result={field:row[column] for field,column in FIELDS.items()}
        result.update({field:branch[field] for field in ('code','name','branch_type','country_code')})
        return {**result,'id':row['id'],'company_id':row['empresa_id'],'status':row['estado'],
                'created_at':row['creado_en'],'updated_at':row['actualizado_en'],'version':row['version']}

    def get(self, company, identifier):
        self.authorize(company)
        return self.view(self.row(identifier))

    def list(self, company, status, limit):
        self.authorize(company)
        if type(limit) is not int or not 1<=limit<=100 or status not in (None,'DRAFT','ACTIVE','PAUSED','SUSPENDED','ARCHIVED'):
            raise HttpError(400,'Invalid node filter',code='invalid_request')
        rows=[self.view(row) for row in self.storage.query(TABLE)
              if row['estado']==status or status is None and row['estado']!='ARCHIVED']
        rows.sort(key=lambda row:(self.sort_key(row['name']),row['id']))
        return rows[:limit]

    def values(self, before, payload):
        if before['estado']=='ARCHIVED':
            raise StorageConflict('Archived nodes are immutable')
        row={**before}
        for field,column in FIELDS.items():
            if field in payload:
                row[column]=payload[field]
        if type(row['acepta_pedidos']) is not bool or type(row['capacidad_diaria']) is not int or row['capacidad_diaria']<0:
            raise HttpError(400,'Invalid node capacity',code='invalid_request')
        for column in ('radio_cobertura_km','pedido_minimo','tarifa_entrega'):
            value=row[column]
            try:
                if isinstance(value,bool):
                    raise ValueError
                value=Decimal(str(value))
                if not value.is_finite() or value<0:
                    raise ValueError
            except (ValueError,InvalidOperation):
                raise HttpError(400,'Invalid node amount',code='invalid_request') from None
            row[column]=value
        if not isinstance(row['ubicacion'],dict) or not isinstance(row['configuracion'],dict):
            raise HttpError(400,'Invalid node configuration',code='invalid_request')
        row.update(version=before['version']+1,actualizado_en=datetime.now(timezone.utc).isoformat())
        return row

    def version(self, row, payload, optional=False):
        if optional and 'version' not in payload:
            return
        if type(payload.get('version')) is not int or payload['version']!=row['version']:
            raise StorageConflict('Stale node version')

    def save(self, before, after, operation, extra=()):
        identifier=(after or before)['id']
        changes=[Mutation(TABLE,{'id':identifier},before,after),*extra,
                 self.context.audit('nodo',identifier,operation)]
        self.context.transact(changes)
        return self.view(after) if after else {'id':identifier,'deleted':True}

    def configure(self, company, identifier, payload):
        self.authorize(company,True,identifier)
        before=self.row(identifier)
        self.version(before,payload,True)
        return self.save(before,self.values(before,payload),'operations.nodes.configure')

    def create(self, company, payload, key):
        self.authorize(company,True)
        command=Command(self.storage,self.context.actor_id,'operations.nodes.create',key,payload,key_limit=128)
        replay,result=command.replay()
        if replay:
            return result
        for field,minimum,maximum in [('code',1,50),('name',2,200),('branch_type',2,30),('country_code',2,2)]:
            if not isinstance(payload.get(field),str) or not minimum<=len(payload[field].strip())<=maximum:
                raise HttpError(400,'Invalid branch identity',code='invalid_request')
        code=payload['code'].strip().upper()
        if any(branch['code']==code for branch in self.storage.query(BRANCHES)):
            raise StorageConflict('Branch code already exists')
        identifier=str(uuid4())
        stamp=datetime.now(timezone.utc).isoformat()
        branch={'id':identifier,'tenant_id':self.storage.scope.tenant_id,'company_id':company,'code':code,
                'name':payload['name'].strip(),'branch_type':payload['branch_type'].strip(),
                'country_code':payload['country_code'].upper(),'address':payload.get('location',{}),'status':'active',
                'created_at':stamp,'updated_at':stamp}
        base={'id':identifier,'tenant_id':self.storage.scope.tenant_id,'empresa_id':company,'estado':'DRAFT',
              'acepta_pedidos':False,'radio_cobertura_km':Decimal(0),'capacidad_diaria':0,'pedido_minimo':Decimal(0),
              'tarifa_entrega':Decimal(0),'apertura':None,'cierre':None,'ubicacion':{},'configuracion':{},
              'version':1,'creado_por':self.context.actor_id,'creado_en':stamp,'actualizado_en':stamp}
        row=self.values(base,payload)
        result={**{field:row[column] for field,column in FIELDS.items()},
                **{field:branch[field] for field in ('code','name','branch_type','country_code')},
                'id':identifier,'company_id':company,'status':'DRAFT','version':2,'created_at':stamp,
                'updated_at':row['actualizado_en']}
        unique={'code':code}
        self.context.transact([Mutation(TABLE,{'id':identifier},None,row),
            Mutation(BRANCHES,{'id':identifier},None,branch),
            Mutation('runtime.branch_codes',unique,None,{**unique,'node_id':identifier}),
            command.mutation(identifier,result),self.context.audit('nodo',identifier,'operations.nodes.create')])
        return result

    def transition(self, company, identifier, payload):
        self.authorize(company,True,identifier)
        before=self.row(identifier)
        self.version(before,payload)
        allowed={('DRAFT','ACTIVE'),('ACTIVE','PAUSED'),('ACTIVE','SUSPENDED'),
                 ('PAUSED','ACTIVE'),('PAUSED','SUSPENDED'),('SUSPENDED','ACTIVE')}
        status=payload.get('status')
        reason=payload.get('reason')
        if (before['estado'],status) not in allowed or not isinstance(reason,str) or not 1<=len(reason.strip())<=500:
            raise StorageConflict('Invalid node transition')
        after={**before,'estado':status,'acepta_pedidos':before['acepta_pedidos'] if status=='ACTIVE' else False,
               'version':before['version']+1,'actualizado_en':datetime.now(timezone.utc).isoformat()}
        return self.save(before,after,'operations.nodes.transition')

    def lifecycle(self, company, identifier, payload, restoring=False):
        self.authorize(company,True,identifier)
        before=self.row(identifier)
        self.version(before,payload)
        reason=payload.get('reason')
        if not isinstance(reason,str) or not 3<=len(reason.strip())<=500:
            raise HttpError(400,'Node reason required',code='invalid_request')
        if (before['estado']=='ARCHIVED') != restoring:
            raise StorageConflict('Invalid node lifecycle transition')
        stamp=datetime.now(timezone.utc).isoformat()
        config={k:v for k,v in before['configuracion'].items() if k not in ('archive_reason','archived_at')}
        config.update({'restore_reason' if restoring else 'archive_reason':reason.strip(),
                       'restored_at' if restoring else 'archived_at':stamp})
        after={**before,'estado':'DRAFT' if restoring else 'ARCHIVED','acepta_pedidos':False,
               'version':before['version']+1,'actualizado_en':stamp,'configuracion':config}
        return self.save(before,after,'operations.nodes.restore' if restoring else 'operations.nodes.archive')

    def archive(self, company, identifier, payload):
        return self.lifecycle(company,identifier,payload)

    def restore(self, company, identifier, payload):
        return self.lifecycle(company,identifier,payload,True)

    def delete(self, company, identifier, payload):
        self.authorize(company,True,identifier)
        before=self.row(identifier)
        self.version(before,payload)
        if before['estado'] not in ('DRAFT','ARCHIVED'):
            raise StorageConflict('Only unused draft or archived nodes can be deleted')
        references={'ventas_digitales.tiendas':'nodo_id','ventas_digitales.tienda_metodos_entrega':'nodo_id',
                    'catalogo.inventarios':'nodo_id','catalogo.reservas_inventario':'nodo_id',
                    'catalogo.movimientos_inventario':'nodo_id','operaciones.pedidos':'sucursal_id',
                    'operaciones.preparaciones':'nodo_id','operaciones.rutas':'nodo_id',
                    'transporte.metodo_entrega_nodos':'nodo_id','administracion.perfiles_tercero':'sucursal_id'}
        if any(row.get(field)==identifier for table,field in references.items() for row in self.storage.query(table)):
            raise StorageConflict('Node has operational references and must remain archived')
        branch=self.storage.get(BRANCHES,{'id':identifier})
        extra=[Mutation(BRANCHES,{'id':identifier},branch,None)]
        if branch:
            key={'code':branch['code']}
            unique=self.storage.get('runtime.branch_codes',key)
            if unique:
                extra.append(Mutation('runtime.branch_codes',key,unique,None))
        return self.save(before,None,'operations.nodes.delete',extra)
