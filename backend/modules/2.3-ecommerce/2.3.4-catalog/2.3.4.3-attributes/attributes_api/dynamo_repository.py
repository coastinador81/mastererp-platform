"""Attribute definitions and category links in a Standard catalog."""
from datetime import datetime, timezone
import re
from uuid import uuid4
from standard_serverless.commands import Command
from standard_serverless.store import Mutation, StorageConflict
from tenant_security.http import HttpError

TABLE = 'catalogo.atributos_definiciones'
LINKS = 'catalogo.atributo_categorias'


def invalid(message):
    raise HttpError(400, message, code='invalid_request')


class DynamoAttributesRepository:
    def __init__(self, context, sort_key):
        self.context, self.storage, self.sort_key = context, context.storage, sort_key

    def require(self, write=False):
        self.context.require('erp.catalog', 'catalog.attributes.write' if write else 'catalog.attributes.read')

    def key(self, code):
        return {'tenant_id':self.storage.scope.tenant_id,'codigo':code}

    def row(self, code):
        row=self.storage.get(TABLE,self.key(code))
        if row is None:
            raise HttpError(404,'Attribute not found',code='not_found')
        return row

    def categories(self, code):
        return sorted(row['categoria_slug'] for row in self.storage.query(LINKS) if row['codigo']==code)

    def view(self, row, categories=None):
        mapping={'code':'codigo','name':'nombre','type':'tipo','required':'requerido','options':'opciones',
                 'unit':'unidad','status':'estado','sort_order':'orden','version':'version','updated_at':'actualizado_en'}
        return {**{key:row[column] for key,column in mapping.items()},
                'category_slugs':self.categories(row['codigo']) if categories is None else sorted(categories)}

    def get(self, code):
        self.require()
        return self.view(self.row(code))

    def list(self, status, search, limit, offset):
        self.require()
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:
            invalid('Invalid pagination')
        pattern='.*'+''.join('.*' if c=='%' else '.' if c=='_' else re.escape(c)
                            for c in (search or '').strip())+'.*'
        rows=[row for row in self.storage.query(TABLE) if (status is None or row['estado']==status)
              and any(re.fullmatch(pattern,row[field],re.IGNORECASE|re.DOTALL) for field in ('nombre','codigo'))]
        rows.sort(key=lambda row:(row['orden'],self.sort_key(row['nombre']),row['codigo']))
        return {'items':[self.view(row) for row in rows[offset:offset+limit]],
                'total':len(rows),'limit':limit,'offset':offset}

    def values(self, before, payload, creating=False):
        mapping={'name':'nombre','required':'requerido','options':'opciones','unit':'unidad',
                 'status':'estado','sort_order':'orden','type':'tipo'}
        allowed=set(mapping)|{'category_slugs'}
        if not creating:
            allowed.remove('type')
        if set(payload)-allowed:
            invalid('Unsupported attribute field')
        row={**before,**{mapping[key]:value for key,value in payload.items() if key in mapping}}
        if not isinstance(row['nombre'],str) or not 1<=len(row['nombre'].strip())<=160:
            invalid('Invalid attribute name')
        row['nombre']=row['nombre'].strip()
        if row['tipo'] not in ('TEXT','NUMBER','BOOLEAN','SELECT','MULTISELECT'):
            invalid('Invalid attribute type')
        if type(row['requerido']) is not bool or not isinstance(row['opciones'],list):
            invalid('Invalid attribute options')
        if (row['tipo'] in ('SELECT','MULTISELECT')) != bool(row['opciones']):
            invalid('Options do not match attribute type')
        if row['estado'] not in ('ACTIVE','INACTIVE') or type(row['orden']) is not int or not 0<=row['orden']<=1000000:
            invalid('Invalid attribute status or order')
        if row['unidad'] is not None:
            if not isinstance(row['unidad'],str) or len(row['unidad'].strip())>40:
                invalid('Invalid attribute unit')
            row['unidad']=row['unidad'].strip() or None
        return row

    def link_changes(self, code, categories):
        if not isinstance(categories,list) or any(not isinstance(c,str) for c in categories) or len(categories)!=len(set(categories)):
            invalid('Invalid category links')
        previous={row['categoria_slug']:row for row in self.storage.query(LINKS) if row['codigo']==code}
        changes=[]
        for category in sorted(set(previous)|set(categories)):
            key={**self.key(code),'categoria_slug':category}
            changes.append(Mutation(LINKS,key,previous.get(category),key if category in categories else None))
            if category in categories:
                category_key={'tenant_id':self.storage.scope.tenant_id,'slug':category}
                row=self.storage.get('catalogo.categorias',category_key)
                if row is None:
                    invalid('Unknown attribute category')
                changes.append(Mutation('catalogo.categorias',category_key,row,row))
        return changes

    def write(self, before, row, payload, command=None):
        categories=payload.get('category_slugs',self.categories(row['codigo']))
        links=self.link_changes(row['codigo'],categories) if 'category_slugs' in payload else []
        result=self.view(row,categories)
        changes=[Mutation(TABLE,self.key(row['codigo']),before,row),*links,
                 self.context.audit('atributo',str(uuid4()),'catalog.attributes.update' if before else 'catalog.attributes.create')]
        if command:
            changes.append(command.mutation(None,result))
        self.context.transact(changes)
        return result

    def create(self, payload, key):
        self.require(True)
        command=Command(self.storage,self.context.actor_id,'catalog.attributes.create',key,payload,key_limit=128)
        replay,result=command.replay()
        if replay:
            return result
        code=payload.get('code')
        if not isinstance(code,str) or not re.fullmatch('[a-z][a-z0-9_]{0,79}',code):
            invalid('Invalid attribute code')
        stamp=datetime.now(timezone.utc).isoformat()
        base={**self.key(code),'nombre':'','tipo':None,'requerido':False,'opciones':[],'unidad':None,
              'estado':'ACTIVE','orden':0,'version':1,'creado_por':self.context.actor_id,
              'creado_en':stamp,'actualizado_en':stamp}
        fields={k:v for k,v in payload.items() if k!='code'}
        return self.write(None,self.values(base,fields,True),fields,command)

    def update(self, code, payload):
        self.require(True)
        before=self.row(code)
        if type(payload.get('version')) is not int or payload['version']!=before['version']:
            raise StorageConflict('Stale attribute version')
        fields={k:v for k,v in payload.items() if k!='version'}
        if not fields:
            invalid('Attribute changes required')
        row=self.values(before,fields)
        row.update(version=before['version']+1,actualizado_en=datetime.now(timezone.utc).isoformat())
        return self.write(before,row,fields)
