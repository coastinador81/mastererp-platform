"""Candidate Products repository. Not selected by live handlers until full routing cutover."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4
from standard_serverless import Mutation, StorageConflict
from standard_serverless.commands import Command
from tenant_security.http import HttpError
from .information import validate_information


def fail(message): raise HttpError(400, message, code='invalid_request')


def numeric_json(value):
    # Existing HTTP validator accepts JSON numbers; convert at the storage boundary.
    if isinstance(value, dict):
        return {key: numeric_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [numeric_json(item) for item in value]
    return Decimal(str(value)) if isinstance(value, float) else value


class DynamoProductsRepository:
    def __init__(self, context, name_sort_key):
        self.context, self.storage, self.sort_key = context, context.storage, name_sort_key

    def require_write(self): self.context.require('erp.catalog', 'catalog.products.write')
    def require_category_write(self): self.context.require('erp.catalog', 'catalog.categories.write')

    @staticmethod
    def view(row):
        return {key: row.get(source) for key, source in [('id','id'),('code','codigo'),('name','nombre'),('description','descripcion'),
          ('price','precio'),('status','estado'),('category_ref','categoria_ref'),('image_url','imagen_url'),('attributes','atributos'),
          ('external_reference','referencia_externa'),('created_at','creado_en'),('updated_at','actualizado_en'),('version','version')]}

    def list(self, status, search, limit, offset=0):
        self.context.require('erp.catalog','catalog.products.read')
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0: fail('Invalid pagination')
        query = (search or '').strip().casefold()
        rows = [row for row in self.storage.query('catalogo.productos') if (status is None or row['estado']==status)
                and (not query or query in row['nombre'].casefold() or query in row['codigo'].casefold())]
        rows.sort(key=lambda row:(self.sort_key(row['nombre']),row['id']))
        return {'items':[self.view(row) for row in rows[offset:offset+limit]],'total':len(rows),'limit':limit,'offset':offset}

    def get(self, product_id):
        self.context.require('erp.catalog','catalog.products.read')
        product_id = str(UUID(str(product_id)))
        row = self.storage.get('catalogo.productos', {'id':product_id})
        if row is None: raise HttpError(404,'Product not found',code='not_found')
        providers = {row['tercero_id']:row for row in self.storage.query('catalogo.proveedores_catalogo')}
        links = [row for row in self.storage.query('catalogo.producto_proveedores') if row['producto_id']==product_id and row['tercero_id'] in providers]
        links.sort(key=lambda row:(not row['preferido'],providers[row['tercero_id']]['codigo'],row['tercero_id']))
        return {**self.view(row),'brand_ref':row.get('marca_ref'),'suppliers':[
            {'id':link['tercero_id'],'supplier_code':link['codigo_proveedor'],'cost':link['costo'],
             'lead_days':link['plazo_dias'],'preferred':link['preferido']} for link in links]}

    def _values(self, payload, before=None):
        before = before or {}
        allowed={'name','description','price','status','category_ref','image_url','attributes','external_reference','brand_ref','suppliers'}
        if set(payload)-allowed: fail('Unknown product fields')
        row = deepcopy(before)
        mapping={'name':'nombre','description':'descripcion','status':'estado','category_ref':'categoria_ref',
                 'image_url':'imagen_url','attributes':'atributos','external_reference':'referencia_externa','brand_ref':'marca_ref'}
        for source,target in mapping.items():
            if source in payload: row[target]=numeric_json(payload[source]) if source=='attributes' else payload[source]
        row.setdefault('descripcion','');row.setdefault('estado','ACTIVE');row.setdefault('atributos',{})
        for field in ['categoria_ref','imagen_url','referencia_externa','marca_ref']:row.setdefault(field,None)
        if not isinstance(row.get('nombre'),str) or not 1<=len(row['nombre'].strip())<=200:fail('Invalid product name')
        row['nombre']=row['nombre'].strip()
        if not isinstance(row['descripcion'],str) or len(row['descripcion'])>2000:fail('Invalid description')
        if 'price' in payload:
            if isinstance(payload['price'],bool):fail('Invalid price')
            try:row['precio']=Decimal(str(payload['price']))
            except InvalidOperation:fail('Invalid price')
        if 'precio' not in row or not row['precio'].is_finite() or row['precio']<=0:fail('Invalid price')
        if row['estado'] not in ['ACTIVE','INACTIVE','DRAFT','DISCONTINUED']:fail('Invalid product status')
        image=row['imagen_url']
        if image is not None and (not isinstance(image,str) or not image.startswith(('https://','/images/'))):fail('Invalid product image')
        if not isinstance(row['atributos'],dict):fail('Invalid attributes')
        validate_information(row['atributos'])
        catalog = row['atributos'].get('_catalog', {})
        if not isinstance(catalog, dict): fail('Invalid catalog attributes')
        variants = catalog.get('variants', [])
        reference = row.get('referencia_externa')
        if reference is not None:
            if not isinstance(reference, str): fail('Invalid external reference')
            row['referencia_externa'] = reference.strip() or None
        if not isinstance(variants,list) or len(variants)>200:fail('Invalid variants')
        skus=set()
        for variant in variants:
            if not isinstance(variant,dict) or not isinstance(variant.get('key'),str) or not isinstance(variant.get('values'),dict):fail('Invalid variant')
            sku=str(variant.get('sku') or '').strip().casefold()
            if sku and sku in skus:fail('Duplicate variant SKU')
            if sku:skus.add(sku)
        return row

    def _reference_guards(self,row):
        guards=[]
        for field,table in [('categoria_ref','catalogo.categorias'),('marca_ref','catalogo.marcas')]:
            if row[field] is not None:
                key={'tenant_id':self.storage.scope.tenant_id,'slug':row[field]}
                reference=self.storage.get(table,key)
                if reference is None:fail('Product reference not found')
                guards.append(Mutation(table,key,reference,reference))
        return guards

    def _unique_reference(self, before, after):
        old = before.get('referencia_externa')
        new = after.get('referencia_externa')
        if old == new:
            return []
        table = 'runtime.product_external_references'
        product = after['id']
        mutations = []
        if old:
            key = {'reference': old}
            owner = self.storage.get(table, key)
            if owner is not None:
                if owner['product_id'] != product:
                    raise StorageConflict('External reference ownership changed')
                mutations.append(Mutation(table, key, owner, None))
        if new:
            # Imported products predate the runtime uniqueness records.
            if any(row['id'] != product and row.get('referencia_externa') == new
                   for row in self.storage.query('catalogo.productos')):
                raise StorageConflict('External reference already in use')
            key = {'reference': new}
            mutations.append(Mutation(table, key, None, {**key, 'product_id': product}))
        return mutations

    def _supplier_changes(self,product_id,payload):
        if 'suppliers' not in payload and 'brand_ref' not in payload:return []
        suppliers=payload.get('suppliers',[])
        if not isinstance(suppliers,list) or len(suppliers)>50:fail('Invalid supplier relations')
        tenant=self.storage.scope.tenant_id
        previous={row['tercero_id']:row for row in self.storage.query('catalogo.producto_proveedores') if row['producto_id']==product_id}
        desired,guards={},[]
        preferred=0
        for source in suppliers:
            if not isinstance(source,dict):fail('Invalid supplier relation')
            identifier=str(UUID(str(source.get('id'))))
            if identifier in desired:fail('Duplicate supplier')
            reference=self.storage.get('catalogo.proveedores_catalogo',{'tenant_id':tenant,'tercero_id':identifier})
            if reference is None:fail('Supplier not found')
            cost=Decimal(str(source['cost'])) if source.get('cost') is not None else None
            lead=source.get('lead_days');selected=source.get('preferred',False)
            if cost is not None and (not cost.is_finite() or cost<0) or lead is not None and (type(lead) is not int or not 0<=lead<=3650) or type(selected) is not bool:fail('Invalid supplier relation')
            preferred+=int(selected)
            desired[identifier]={'tenant_id':tenant,'producto_id':product_id,'tercero_id':identifier,
              'codigo_proveedor':source.get('supplier_code') or None,'costo':cost,'plazo_dias':lead,'preferido':selected}
            guards.append(Mutation('catalogo.proveedores_catalogo',{'tenant_id':tenant,'tercero_id':identifier},reference,reference))
        if preferred>1:fail('Only one preferred supplier allowed')
        changes=[Mutation('catalogo.producto_proveedores',{'tenant_id':tenant,'producto_id':product_id,'tercero_id':identifier},previous.get(identifier),desired.get(identifier)) for identifier in sorted(set(previous)|set(desired))]
        return changes+guards

    def create(self,payload,idempotency_key):
        self.require_write()
        command=Command(self.storage,self.context.actor_id,'catalog.products.create',idempotency_key,numeric_json(payload),key_limit=128)
        replay,result=command.replay()
        if replay:return result
        identifier=str(uuid4());now=datetime.now(timezone.utc).isoformat()
        row={**self._values(payload),'id':identifier,'tenant_id':self.storage.scope.tenant_id,
             'codigo':'PRD-'+identifier.replace('-','')[:12].upper(),'version':1,'creado_por':self.context.actor_id,'creado_en':now,'actualizado_en':now}
        guards=self._reference_guards(row)
        result={**self.view(row),'brand_ref':row['marca_ref'],'suppliers':deepcopy(payload.get('suppliers',[]))}
        changes=[Mutation('catalogo.productos',{'id':identifier},None,row),*guards,*self._unique_reference({},row),*self._supplier_changes(identifier,payload),
                 self.context.audit('producto',identifier,'catalog.products.create'),command.mutation(identifier,result)]
        self.context.transact(changes)
        return result

    def update(self,product_id,payload):
        self.require_write()
        product_id=str(UUID(str(product_id)))
        before=self.storage.get('catalogo.productos',{'id':product_id})
        if before is None:raise HttpError(404,'Product not found',code='not_found')
        if type(payload.get('version')) is not int or payload['version']!=before['version']:raise StorageConflict('Stale product version')
        changes={key:value for key,value in payload.items() if key!='version'}
        if not changes:fail('No product changes')
        after=self._values(changes,before)
        after.update(version=before['version']+1,actualizado_en=datetime.now(timezone.utc).isoformat())
        self.context.transact([Mutation('catalogo.productos',{'id':product_id},before,after),*self._reference_guards(after),
                              *self._unique_reference(before,after),*self._supplier_changes(product_id,changes),self.context.audit('producto',product_id,'catalog.products.update')])
        return self.get(product_id)
