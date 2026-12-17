"""Versioned category tree in the bound Standard catalog."""
from datetime import datetime, timezone
import re
from uuid import uuid4
from standard_serverless.commands import Command
from standard_serverless.store import Mutation, StorageConflict
from tenant_security.http import HttpError


TABLE = 'catalogo.categorias'


def invalid(message):
    raise HttpError(400, message, code='invalid_request')


class DynamoCategoriesRepository:
    def __init__(self, context, sort_key):
        self.context, self.storage, self.sort_key = context, context.storage, sort_key

    def require(self, write=False):
        self.context.require('erp.catalog', 'catalog.categories.write' if write else 'catalog.categories.read')

    def key(self, slug):
        return {'tenant_id': self.storage.scope.tenant_id, 'slug': slug}

    def row(self, slug):
        row = self.storage.get(TABLE, self.key(slug))
        if row is None:
            raise HttpError(404, 'Category not found', code='not_found')
        return row

    def view(self, row):
        mapping = {'slug':'slug','name':'nombre','description':'descripcion','parent_slug':'padre_slug',
                   'status':'estado','image_url':'imagen_url','sort_order':'orden','version':'version',
                   'updated_at':'actualizado_en'}
        result = {field: row[column] for field, column in mapping.items()}
        result['product_count'] = sum(product.get('categoria_ref') == row['slug']
                                      for product in self.storage.query('catalogo.productos'))
        return result

    def get(self, slug):
        self.require()
        return self.view(self.row(slug))

    def list(self, status, search, limit, offset):
        self.require()
        if type(limit) is not int or not 1 <= limit <= 100 or type(offset) is not int or offset < 0:
            invalid('Invalid pagination')
        if search is not None and not isinstance(search, str):
            invalid('Invalid search')
        pattern = '.*' + ''.join('.*' if char == '%' else '.' if char == '_' else re.escape(char)
                                for char in (search or '').strip()) + '.*'
        rows = [row for row in self.storage.query(TABLE)
                if (status is None or row['estado'] == status)
                and any(re.fullmatch(pattern, row[field], re.IGNORECASE | re.DOTALL)
                        for field in ('nombre', 'slug'))]
        rows.sort(key=lambda row: (row['orden'], self.sort_key(row['nombre']), row['slug']))
        return {'items':[self.view(row) for row in rows[offset:offset+limit]],
                'total':len(rows),'limit':limit,'offset':offset}

    def values(self, payload, before):
        mapping = {'name':'nombre','description':'descripcion','parent_slug':'padre_slug',
                   'status':'estado','image_url':'imagen_url','sort_order':'orden'}
        if set(payload) - set(mapping):
            invalid('Unsupported category field')
        row = {**before, **{mapping[key]: value for key, value in payload.items()}}
        for field in ('nombre','descripcion'):
            value = row.get(field)
            if not isinstance(value, str):
                invalid('Invalid category text')
            row[field] = value.strip()
        if not 1 <= len(row['nombre']) <= 160 or len(row['descripcion']) > 1000:
            invalid('Invalid category text')
        if row['estado'] not in ('ACTIVE','INACTIVE'):
            invalid('Invalid category status')
        if type(row['orden']) is not int or not 0 <= row['orden'] <= 1000000:
            invalid('Invalid category order')
        for field in ('padre_slug','imagen_url'):
            if row[field] is not None:
                if not isinstance(row[field], str):
                    invalid('Invalid category reference')
                row[field] = row[field].strip() or None
        if row['imagen_url'] is not None and not row['imagen_url'].startswith(('https://','/images/')):
            invalid('Invalid category image')
        return row

    def hierarchy(self, row):
        guards, visited = [], {row['slug']}
        parent = row['padre_slug']
        while parent:
            if parent in visited:
                raise StorageConflict('Category cycle')
            visited.add(parent)
            ancestor = self.row(parent)
            guards.append(Mutation(TABLE, self.key(parent), ancestor, ancestor))
            parent = ancestor['padre_slug']
        return guards

    def write(self, before, after, command=None):
        book_key = {'name':'categories'}
        book = self.storage.get('runtime.catalog_trees', book_key)
        changes = [Mutation(TABLE, self.key(after['slug']), before, after),
                   Mutation('runtime.catalog_trees', book_key, book,
                            {**book_key,'version':(book or {}).get('version',0)+1}),
                   *self.hierarchy(after),
                   self.context.audit('categoria', str(uuid4()),
                                      'catalog.categories.update' if before else 'catalog.categories.create')]
        result = self.view(after)
        if command:
            changes.append(command.mutation(None, result))
        self.context.transact(changes)
        return result

    def create(self, payload, key):
        self.require(True)
        command = Command(self.storage, self.context.actor_id, 'catalog.categories.create', key, payload, key_limit=128)
        replay, result = command.replay()
        if replay:
            return result
        slug = payload.get('slug')
        if not isinstance(slug, str) or len(slug) > 80 or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', slug):
            invalid('Invalid category slug')
        stamp = datetime.now(timezone.utc).isoformat()
        base = {**self.key(slug),'nombre':'','descripcion':'','padre_slug':None,'estado':'ACTIVE',
                'imagen_url':None,'orden':0,'version':1,'creado_por':self.context.actor_id,
                'creado_en':stamp,'actualizado_en':stamp}
        return self.write(None, self.values({k:v for k,v in payload.items() if k != 'slug'}, base), command)

    def update(self, slug, payload):
        self.require(True)
        before = self.row(slug)
        if type(payload.get('version')) is not int or payload['version'] != before['version']:
            raise StorageConflict('Stale category version')
        changes = {key:value for key,value in payload.items() if key != 'version'}
        if not changes:
            invalid('Category changes required')
        after = self.values(changes, before)
        after.update(version=before['version']+1, actualizado_en=datetime.now(timezone.utc).isoformat())
        return self.write(before, after)
