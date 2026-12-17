"""Public store projections for the verified operational binding."""
from copy import deepcopy
from decimal import Decimal
from tenant_security.http import HttpError
from standard_serverless.delivery import DeliveryPlanner
from standard_serverless.shipping import connected
from standard_serverless.store import StorageConflict


class PublicEcommerceProjection:
    def __init__(self, storage, name_sort_key=None):
        self.storage = storage
        self.name_sort_key = name_sort_key or (lambda value: value)

    def store(self, domain):
        if not isinstance(domain, str): raise HttpError(400, 'Store domain required', code='invalid_request')
        stores = [row for row in self.storage.query('ventas_digitales.tiendas')
                  if row['dominio'].lower() == domain.lower() and row['estado'] == 'ACTIVE']
        if len(stores) != 1: raise HttpError(404, 'Store not found', code='not_found')
        return stores[0]

    def public_catalog(self, domain, limit, node_id=None, offset=0):
        if type(limit) is not int or not 1 <= limit <= 200 or type(offset) is not int or offset < 0:
            raise HttpError(400, 'Invalid pagination', code='invalid_request')
        store = self.store(domain)
        selected_id = str(node_id) if node_id is not None else store['nodo_id']
        nodes = [row for row in self.storage.query('operaciones.nodos') if row['estado'] == 'ACTIVE' and row['acepta_pedidos']]
        selected = next((row for row in nodes if row['id'] == selected_id), None)
        if selected is None: raise HttpError(404, 'Store node unavailable', code='not_found')
        branches = {row['id']: row for row in self.storage.query('organizacion.branches')}
        visible_nodes = [{'id': row['id'], 'name': branches[row['id']]['name']} for row in nodes if row['id'] in branches]
        visible_nodes.sort(key=lambda row: self.name_sort_key(row['name']))
        categories = [row for row in self.storage.query('catalogo.categorias') if row['estado'] == 'ACTIVE']
        categories.sort(key=lambda row: (row['orden'], self.name_sort_key(row['nombre'])))
        inventory = {row['producto_id']: row for row in self.storage.query('catalogo.inventarios') if row['nodo_id'] == selected_id}
        products = []
        for row in self.storage.query('catalogo.productos'):
            stock = inventory.get(row['id'])
            if row['estado'] != 'ACTIVE' or stock is not None and not stock['ventas_habilitadas']: continue
            available = Decimal(0) if stock is None else stock['existencia'] - stock['reservado']
            products.append({'id': row['id'], 'name': row['nombre'], 'description': row['descripcion'],
                             'price': row['precio'], 'image_url': row['imagen_url'], 'category_ref': row['categoria_ref'],
                             'brand_ref': row.get('marca_ref'), 'attributes': deepcopy(row['atributos']), 'available': available})
        products.sort(key=lambda row: (self.name_sort_key(row['name']), row['id']))
        configuration = deepcopy(store['configuracion'])
        configuration['deliveryFee'] = selected['tarifa_entrega']
        # Provider checks/exchange rates remain a separate conformance requirement.
        if configuration.get('paymentProviders', {}).get('paypal', {}).get('enabled'):
            raise HttpError(503, 'Provider publication parity is pending', code='serverless_contract_pending')
        currency = configuration.get('currency')
        payments = configuration.get('payments', {})
        if currency == 'VES' or currency == 'USD' and (payments.get('pago-movil') or payments.get('transferencia')):
            raise HttpError(503, 'Exchange-rate parity is pending', code='serverless_contract_pending')
        return {'store': {'id': store['id'], 'name': store['nombre'], 'node_id': selected_id,
                          'default_node_id': store['nodo_id'], 'branding': deepcopy(store['marca']),
                          'configuration': configuration, 'modules': deepcopy(store['modulos']), 'nodes': visible_nodes},
                'categories': [{'slug': row['slug'], 'name': row['nombre'], 'image_url': row['imagen_url']} for row in categories],
                'products': products[offset:offset + limit]}

    def delivery_quote(self, domain, node_id, method_id, subtotal, delivery):
        if not isinstance(delivery, dict):
            raise HttpError(400, 'Delivery destination required', code='invalid_request')
        try:
            return DeliveryPlanner(self.storage).quote(self.store(domain), node_id, method_id, delivery, subtotal)
        except ValueError as error:
            raise HttpError(400, 'Invalid delivery quote', code='invalid_request') from error

    def public_delivery_methods(self, domain, node_id):
        if node_id is None: raise HttpError(400, 'Store node required', code='invalid_request')
        store = self.store(domain)
        methods = {row['id']: row for row in self.storage.query('transporte.metodos_entrega') if row['activo']}
        publications = self.storage.query('ventas_digitales.tienda_metodos_entrega')
        result = []
        for publication in publications:
            if publication['tienda_id'] != store['id'] or publication['nodo_id'] != str(node_id) or not publication['habilitado']: continue
            method = methods.get(publication['metodo_id'])
            if method is None: continue
            if method['tipo'] == 'EXTERNAL_CARRIER':
                try:
                    connected(self.storage, method['id'])
                except StorageConflict:
                    continue
            configuration = {**deepcopy(method['configuracion']), **deepcopy(publication['configuracion'])}
            configuration.pop('internal', None)
            item = {'id': method['id'], 'type': method['tipo'], 'name': method['nombre'], 'description': method['descripcion'],
                    'node_id': publication['nodo_id'], 'position': publication['orden'], 'default': publication['predeterminado'],
                    'configuration': configuration}
            result.append(((publication['orden'], method['prioridad'], self.name_sort_key(method['nombre']), method['id']), item))
        return [item for _, item in sorted(result, key=lambda entry: entry[0])]
