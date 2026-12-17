"""Brand master scoped to the Standard catalog binding."""
from datetime import datetime, timezone
import re
from uuid import uuid4
from standard_serverless.commands import Command
from standard_serverless.store import Mutation, StorageConflict
from tenant_security.http import HttpError

TABLE = 'catalogo.marcas'


class DynamoBrandsRepository:
    def __init__(self, context, sort_key):
        self.context, self.storage, self.sort_key = context, context.storage, sort_key

    def require(self, write=False):
        self.context.require('erp.catalog', 'catalog.brands.write' if write else 'catalog.brands.read')

    def key(self, slug):
        return {'tenant_id':self.storage.scope.tenant_id, 'slug':slug}

    def row(self, slug):
        row = self.storage.get(TABLE, self.key(slug))
        if row is None:
            raise HttpError(404,'Brand not found',code='not_found')
        return row

    def view(self, row):
        mapping = {'slug':'slug','name':'nombre','description':'descripcion','logo_url':'logo_url',
                   'website_url':'sitio_url','status':'estado','version':'version','updated_at':'actualizado_en'}
        return {**{key:row[column] for key,column in mapping.items()},
                'product_count':sum(product.get('marca_ref')==row['slug']
                                    for product in self.storage.query('catalogo.productos'))}

    def get(self, slug):
        self.require()
        return self.view(self.row(slug))

    def list(self, status, search, limit, offset):
        self.require()
        if type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0:
            raise HttpError(400,'Invalid pagination',code='invalid_request')
        pattern = '.*'+''.join('.*' if char=='%' else '.' if char=='_' else re.escape(char)
                              for char in (search or '').strip())+'.*'
        rows = [row for row in self.storage.query(TABLE) if (status is None or row['estado']==status)
                and any(re.fullmatch(pattern,row[field],re.IGNORECASE|re.DOTALL) for field in ('nombre','slug'))]
        rows.sort(key=lambda row:(self.sort_key(row['nombre']),row['slug']))
        return {'items':[self.view(row) for row in rows[offset:offset+limit]],
                'total':len(rows),'limit':limit,'offset':offset}

    def values(self, before, payload):
        mapping = {'name':'nombre','description':'descripcion','logo_url':'logo_url',
                   'website_url':'sitio_url','status':'estado'}
        if set(payload)-set(mapping):
            raise HttpError(400,'Unsupported brand field',code='invalid_request')
        row = {**before, **{mapping[key]:value for key,value in payload.items()}}
        for field in ('nombre','descripcion'):
            if not isinstance(row[field],str):
                raise HttpError(400,'Invalid brand text',code='invalid_request')
            row[field]=row[field].strip()
        if not 1<=len(row['nombre'])<=160 or len(row['descripcion'])>1000 or row['estado'] not in ('ACTIVE','INACTIVE'):
            raise HttpError(400,'Invalid brand values',code='invalid_request')
        for field,prefix in [('logo_url',('https://','/images/')),('sitio_url',('https://',))]:
            value=row[field]
            if value is not None:
                if not isinstance(value,str):
                    raise HttpError(400,'Invalid brand URL',code='invalid_request')
                value=value.strip() or None
                if value is not None and not value.startswith(prefix):
                    raise HttpError(400,'Invalid brand URL',code='invalid_request')
                row[field]=value
        return row

    def create(self, payload, key):
        self.require(True)
        command=Command(self.storage,self.context.actor_id,'catalog.brands.create',key,payload,key_limit=128)
        replay,result=command.replay()
        if replay:
            return result
        slug=payload.get('slug')
        if not isinstance(slug,str) or len(slug)>80 or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*',slug):
            raise HttpError(400,'Invalid brand slug',code='invalid_request')
        stamp=datetime.now(timezone.utc).isoformat()
        row=self.values({**self.key(slug),'nombre':'','descripcion':'','logo_url':None,'sitio_url':None,
                         'estado':'ACTIVE','version':1,'creado_en':stamp,'actualizado_en':stamp,
                         'creado_por':self.context.actor_id},{k:v for k,v in payload.items() if k!='slug'})
        result=self.view(row)
        self.context.transact([Mutation(TABLE,self.key(slug),None,row),
                               command.mutation(None,result),
                               self.context.audit('marca',str(uuid4()),'catalog.brands.create')])
        return result

    def update(self, slug, payload):
        self.require(True)
        before=self.row(slug)
        if type(payload.get('version')) is not int or payload['version']!=before['version']:
            raise StorageConflict('Stale brand version')
        changes={k:v for k,v in payload.items() if k!='version'}
        if not changes:
            raise HttpError(400,'Brand changes required',code='invalid_request')
        after=self.values(before,changes)
        after.update(version=before['version']+1,actualizado_en=datetime.now(timezone.utc).isoformat())
        self.context.transact([Mutation(TABLE,self.key(slug),before,after),
                               self.context.audit('marca',str(uuid4()),'catalog.brands.update')])
        return self.view(after)
