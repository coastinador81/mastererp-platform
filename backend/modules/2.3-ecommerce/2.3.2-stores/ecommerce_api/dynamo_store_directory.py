"""Company store directory and per-operator selection in Standard storage."""
from datetime import datetime, timezone
from copy import deepcopy
from tenant_security.http import HttpError
from standard_serverless.store import Mutation


from . import dynamo_invitations, dynamo_store_configuration, dynamo_fiscal_profile, dynamo_domains
from .dynamo_provider_publication import current_connections


class StoreDirectory:
    def __init__(self, context, company_profile, sort_key, reserve_domain=None, update_company_profile=None):
        self.context = context
        self.storage = context.storage
        self.read_company_profile = company_profile
        self.update_company_profile = update_company_profile
        self.sort_key = sort_key
        self.reserve_domain = reserve_domain

    def company_profile(self, company):
        self.authorize(company)
        return self.read_company_profile(company)

    def authorize(self, company):
        if company != self.storage.scope.company_id:
            raise PermissionError('Company outside operational scope')
        self.context.require('digital_sales.ecommerce', 'digital_sales.ecommerce.read')

    def payment_providers(self, company):
        self.authorize(company)
        _, latest = current_connections(self.storage)
        return [{'provider_code': code.lower(),
                 **{key: deepcopy(row[key]) for key in ('status', 'charges_enabled',
                    'payouts_enabled', 'requirements_due_count', 'updated_at')},
                 'methods': deepcopy(row['payment_methods'])}
                for code, row in sorted(latest.items())]

    def view(self, row, profile):
        fields = {'id':'id', 'company_id':'empresa_id', 'node_id':'nodo_id', 'domain':'dominio',
                  'name':'nombre', 'status':'estado', 'branding':'marca', 'configuration':'configuracion',
                  'modules':'modulos', 'version':'version', 'updated_at':'actualizado_en'}
        return {**{key: row[source] for key, source in fields.items()}, 'company_profile': profile}

    def store(self, store_id):
        row = self.storage.get('ventas_digitales.tiendas', {'id': store_id})
        if row is None:
            raise HttpError(404, 'Store not found', code='not_found')
        return row

    def list(self, company, limit):
        self.authorize(company)
        if type(limit) is not int or not 1 <= limit <= 101:
            raise HttpError(400, 'Invalid limit', code='invalid_request')
        rows = sorted(self.storage.query('ventas_digitales.tiendas'),
                      key=lambda row: (self.sort_key(row['nombre']), row['id']))
        profile = self.company_profile(company)
        return [self.view(row, profile) for row in rows[:limit]]

    def get(self, company, store_id):
        self.authorize(company)
        return self.view(self.store(store_id), self.company_profile(company))

    def preference_key(self, company):
        return {'tenant_id': self.storage.scope.tenant_id, 'company_id': company, 'user_id': self.context.actor_id}

    def selected_store(self, company):
        self.authorize(company)
        preference = self.storage.get('plataforma.user_company_store_preferences', self.preference_key(company))
        if preference and self.storage.get('ventas_digitales.tiendas', {'id': preference['store_id']}):
            return preference['store_id']
        return None

    def select_store(self, company, store_id):
        self.authorize(company)
        store = self.store(store_id)
        key = self.preference_key(company)
        table = 'plataforma.user_company_store_preferences'
        before = self.storage.get(table, key)
        audit = self.context.audit('tienda', store_id, 'digital_sales.ecommerce.store.select')
        self.context.transact([Mutation('ventas_digitales.tiendas', {'id': store_id}, store, store),
                               Mutation(table, key, before, {**key, 'store_id': store_id,
                                        'updated_at': datetime.now(timezone.utc).isoformat()}), audit])
        return store_id

    def create_invitation(self, company, store_id, customer, digest, expires):
        return dynamo_invitations.create(self.context, company, store_id, customer, digest, expires)

    def configure(self, company, identifier, payload):
        if identifier is None:
            return dynamo_store_configuration.create(self, company, payload)
        return dynamo_store_configuration.update(self, company, identifier, payload)


    def domains(self, company, store_id):
        return dynamo_domains.read(self, company, store_id)

    def request_domain(self, company, store_id, domain, kind, version):
        if not callable(self.reserve_domain):
            raise HttpError(503, 'Domain registry unavailable', code='storage_unavailable')
        return dynamo_domains.request(self, company, store_id, domain, kind, version)


    def delete_draft(self, company, identifier, version, confirmation):
        return dynamo_store_configuration.delete(self, company, identifier, version, confirmation)
