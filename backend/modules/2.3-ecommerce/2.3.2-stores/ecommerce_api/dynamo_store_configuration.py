"""Versioned updates to existing company stores."""
from datetime import datetime, timezone
import hashlib
import json
from standard_serverless.store import wire
from standard_serverless.store import Mutation, StorageConflict, StorageNotActive
from tenant_security.http import HttpError
from . import dynamo_fiscal_profile
from .dynamo_provider_publication import validate as validate_provider_publication


def invalid(message):
    raise HttpError(400, message, code='invalid_request')


def update(directory, company, identifier, payload):
    directory.authorize(company)
    node = payload.get('node_id')
    directory.context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.write', node)
    before = directory.store(identifier)
    receipt_key = {'store_id':identifier,'actor_id':directory.context.actor_id,'version':payload.get('version')}
    if type(payload.get('version')) is not int:
        raise StorageConflict('Store version required')
    fingerprint = hashlib.sha256(json.dumps(wire(payload), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    receipt = directory.storage.get('runtime.store_configuration_commands', receipt_key)
    if receipt is not None:
        if receipt['fingerprint'] != fingerprint or before['version'] != payload['version'] + 1:
            raise StorageConflict('Store command conflicts with a later change')
        profile = directory.company_profile(company)
        submitted = payload.get('company_profile')
        if submitted is not None:
            expected = {key:(value.strip().upper() if key == 'tax_identifier' else value.strip())
                        for key,value in submitted.items()}
            if any((profile.get(key) or '') != value for key,value in expected.items()):
                raise StorageConflict('Fiscal profile changed; refresh before retrying')
        return directory.view(before, profile)
    if payload['version'] != before['version']:
        raise StorageConflict('Store version changed')
    changes = payload.get('changes')
    if not isinstance(changes, dict):
        invalid('Store changes must be an object')
    domain = (payload.get('domain') or before['dominio']).strip().lower()
    if domain != before['dominio']:
        raise StorageNotActive('Domain changes require domain provisioning')
    name = (payload.get('name') or before['nombre']).strip() or before['nombre']
    if len(name) > 160:
        invalid('Invalid store name')
    after = {**before, 'nombre': name, 'nodo_id': node or before['nodo_id'],
             'version': before['version'] + 1, 'actualizado_en': datetime.now(timezone.utc).isoformat()}
    for key, column, kind in [('branding','marca',dict), ('configuration','configuracion',dict),
                              ('modules','modulos',list), ('status','estado',str)]:
        if key in changes:
            if not isinstance(changes[key], kind):
                invalid('Invalid store ' + key)
            after[column] = changes[key]
    if after['estado'] not in ('ACTIVE','PAUSED','DRAFT'):
        invalid('Invalid store status')
    old_config, config = before['configuracion'], after['configuracion']
    if config.get('paymentProviders') and old_config.get('currency') != config.get('currency'):
        raise StorageNotActive('Currency changes require provider currency verification')
    provider_guards = validate_provider_publication(directory.storage, config) if 'configuration' in changes else []
    profile, fiscal_changes = dynamo_fiscal_profile.change(
        directory, company, payload.get('company_profile'), after['actualizado_en'])
    current_node = directory.storage.get('operaciones.nodos', {'id': after['nodo_id']})
    if current_node is None:
        invalid('Unknown store node')
    directory.context.transact([
        Mutation('operaciones.nodos', {'id': after['nodo_id']}, current_node, current_node),
        Mutation('ventas_digitales.tiendas', {'id': identifier}, before, after),
        *fiscal_changes, *provider_guards,
        Mutation('runtime.store_configuration_commands', receipt_key, None,
                 {**receipt_key,'fingerprint':fingerprint}),
        directory.context.audit('tienda', identifier, 'digital_sales.ecommerce.configure')])
    return directory.view(after, profile)


def create(directory, company, payload):
    from uuid import UUID, uuid4
    import re
    directory.authorize(company)
    node=str(UUID(str(payload.get('node_id'))))
    directory.context.require('digital_sales.ecommerce','digital_sales.ecommerce.write',node)
    name=payload.get('name')
    domain=payload.get('domain')
    if not isinstance(name,str) or not 1<=len(name.strip())<=160:
        invalid('Invalid store name')
    if not isinstance(domain,str):
        invalid('Invalid store domain')
    domain=domain.strip().lower()
    if not re.fullmatch('[a-z0-9.-]+',domain):
        invalid('Invalid store domain')
    changes=payload.get('changes') or {}
    if not isinstance(changes,dict):
        invalid('Invalid store changes')
    branding=changes.get('branding',{})
    configuration=changes.get('configuration',{})
    modules=changes.get('modules',[])
    if not isinstance(branding,dict) or not isinstance(configuration,dict) or not isinstance(modules,list):
        invalid('Invalid store configuration')
    provider_guards = validate_provider_publication(directory.storage, configuration)
    branch=directory.storage.get('operaciones.nodos',{'id':node})
    if branch is None:
        invalid('Unknown store node')
    identifier=str(uuid4())
    if not callable(directory.reserve_domain):
        raise StorageNotActive('Domain ownership registry unavailable')
    directory.reserve_domain(company,identifier,domain)
    stamp=datetime.now(timezone.utc).isoformat()
    profile,fiscal_changes=dynamo_fiscal_profile.change(directory,company,payload.get('company_profile'),stamp)
    row={'id':identifier,'tenant_id':directory.storage.scope.tenant_id,'empresa_id':company,'nodo_id':node,
         'dominio':domain,'nombre':name.strip(),'estado':'DRAFT','marca':branding,'configuracion':configuration,
         'modulos':modules,'version':1,'creado_por':directory.context.actor_id,'creado_en':stamp,'actualizado_en':stamp}
    directory.context.transact([Mutation('operaciones.nodos',{'id':node},branch,branch),
        Mutation('ventas_digitales.tiendas',{'id':identifier},None,row),*fiscal_changes,*provider_guards,
        directory.context.audit('tienda',identifier,'digital_sales.ecommerce.configure')])
    return directory.view(row,profile)


def delete(directory, company, identifier, version, confirmation):
    directory.authorize(company)
    before=directory.store(identifier)
    directory.context.require('digital_sales.ecommerce','digital_sales.ecommerce.write',before['nodo_id'])
    if type(version) is not int or version!=before['version']:
        raise StorageConflict('Stale store version')
    if before['estado']!='DRAFT':
        raise StorageConflict('Only unused draft stores can be deleted')
    if confirmation!=before['nombre']:
        invalid('Store name confirmation does not match')
    for table in ('ventas_digitales.cliente_invitaciones','integraciones.proveedor_pago_intentos'):
        if any(row.get('tienda_id')==identifier for row in directory.storage.query(table)):
            raise StorageConflict('Store has commercial activity')
    if any(row.get('action')=='digital_sales.storefront.checkout'
           and (row.get('metadata') or {}).get('tienda_id')==identifier
           for row in directory.storage.query('auditoria.events')):
        raise StorageConflict('Store has orders')
    changes=[]
    for row in directory.storage.query('ventas_digitales.tienda_dominios'):
        if row['tienda_id']!=identifier:
            continue
        if row['referencias_recursos'] or row['estado'] in ('CERTIFICATE_PENDING','PUBLISHING','READY','ACTIVE','REMOVING'):
            raise StorageConflict('Store domain infrastructure requires removal')
        changes.append(Mutation('ventas_digitales.tienda_dominios',{'id':row['id']},row,None))
    for row in directory.storage.query('ventas_digitales.tienda_metodos_entrega'):
        if row['tienda_id']==identifier:
            key={field:row[field] for field in ('tenant_id','empresa_id','tienda_id','metodo_id','nodo_id')}
            changes.append(Mutation('ventas_digitales.tienda_metodos_entrega',key,row,None))
    for row in directory.storage.query('plataforma.user_company_store_preferences'):
        if row['store_id']==identifier:
            key={field:row[field] for field in ('tenant_id','company_id','user_id')}
            changes.append(Mutation('plataforma.user_company_store_preferences',key,row,None))
    directory.context.transact([*changes,Mutation('ventas_digitales.tiendas',{'id':identifier},before,None),
                                directory.context.audit('tienda',identifier,'digital_sales.ecommerce.store.delete')])
    return {'id':identifier,'name':before['nombre'],'domain':before['dominio'],'deleted':True}
