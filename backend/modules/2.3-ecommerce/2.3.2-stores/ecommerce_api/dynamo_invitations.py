"""Scoped creation and single-use redemption of buyer invitations."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4
from standard_serverless.store import Mutation, StorageConflict
from standard_serverless.timestamps import parse_instant
from tenant_security.http import HttpError

TABLE = 'ventas_digitales.cliente_invitaciones'
LINKS = 'ventas_digitales.cliente_identidades'


def create(context, company, store_id, customer, digest, expires):
    storage = context.storage
    if company != storage.scope.company_id:
        raise PermissionError('Company outside invitation scope')
    context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.write')
    now = datetime.now(timezone.utc)
    if not now < expires <= now + timedelta(days=7):
        raise HttpError(400, 'Invalid invitation expiry', code='invalid_request')
    store = storage.get('ventas_digitales.tiendas', {'id': store_id})
    profile = next((p for p in storage.query('administracion.perfiles_tercero')
                    if p['tercero_id'] == customer and p['rol'] == 'cliente'), None)
    if not store or store['estado'] != 'ACTIVE' or not profile:
        raise HttpError(404, 'Invitation scope unavailable', code='not_found')
    identifier = str(uuid4())
    row = {'id': identifier, 'tenant_id': storage.scope.tenant_id, 'empresa_id': company, 'tienda_id': store_id,
           'cliente_id': customer, 'estado': 'PENDING', 'token_sha256': digest, 'expira_en': expires.isoformat(),
           'creado_en': now.isoformat(), 'creado_por': context.actor_id, 'reclamado_por': None, 'reclamado_en': None}
    context.transact([Mutation(TABLE, {'id': identifier}, None, row),
                      Mutation('ventas_digitales.tiendas', {'id': store_id}, store, store),
                      Mutation('administracion.perfiles_tercero', {'id': profile['id']}, profile, profile),
                      context.audit('cliente_invitacion', identifier, 'digital_sales.storefront.invitation.create')])
    return {'invitation_id': identifier, 'expires_at': row['expira_en']}


def invitation(projection, domain, token):
    if not isinstance(token, str) or len(token) < 32:
        raise HttpError(400, 'Invitation token required', code='invalid_request')
    store = projection.store(domain)
    digest = sha256(token.encode()).hexdigest()
    matches = [row for row in projection.storage.query(TABLE)
               if row['token_sha256'] == digest and row['tienda_id'] == store['id']]
    if len(matches) != 1:
        raise HttpError(404, 'Invitation not found', code='not_found')
    row = matches[0]
    if row['estado'] != 'CLAIMED' and (row['estado'] != 'PENDING'
            or parse_instant(row['expira_en']) <= datetime.now(timezone.utc)):
        raise PermissionError('Invitation unavailable')
    return row


def redeem(portal, actor, row):
    customer = row['cliente_id']
    scope = portal.scoped_key(customer)
    result = {'tenant_id': scope['tenant_id'], 'company_id': scope['empresa_id'],
              'store_id': row['tienda_id'], 'customer_id': customer}
    linked = portal.storage.get(LINKS, scope)
    if row['estado'] == 'CLAIMED':
        if linked and linked['user_id'] == actor == row['reclamado_por']:
            return {**result, 'replayed': True}
        raise StorageConflict('Invitation already claimed')
    if linked or any(link['user_id'] == actor for link in portal.storage.query(LINKS)):
        raise StorageConflict('Customer identity conflict')
    now = datetime.now(timezone.utc)
    if row['estado'] != 'PENDING' or parse_instant(row['expira_en']) <= now:
        raise PermissionError('Invitation unavailable')
    stamp = now.isoformat()
    portal.commit([Mutation(TABLE, {'id': row['id']}, row,
                            {**row, 'estado':'CLAIMED', 'reclamado_por':actor, 'reclamado_en':stamp}),
                   Mutation(LINKS, scope, None, {**scope, 'user_id':actor, 'creado_en':stamp}),
                   Mutation('runtime.customer_registrations', {'user_id':actor}, None,
                            {'user_id':actor, 'cliente_id':customer}),
                   portal.audit(actor, 'cliente', customer, 'digital_sales.storefront.identity.claim')])
    return {**result, 'replayed':False}
