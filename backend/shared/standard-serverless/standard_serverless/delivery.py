"""Candidate Standard delivery rules; parity with SQL 092/183 required before routing."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import math
import re
from .store import Mutation, StorageConflict
from .shipping import connected


def amount(value):
    if isinstance(value, (float, bool)):
        raise ValueError('Exact numeric delivery amount required')
    try: result = Decimal(str(value))
    except InvalidOperation: raise ValueError('Invalid delivery amount') from None
    if not result.is_finite() or result < 0: raise ValueError('Invalid delivery amount')
    return result


def rounded(value, places=2):
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def calculate(rule, subtotal, distance):
    if not isinstance(rule, dict): raise ValueError('Delivery rule required')
    subtotal, distance = amount(subtotal), amount(distance)
    kind, currency = rule.get('kind', 'FREE'), rule.get('currency', 'USD').upper()
    if kind not in ('FREE', 'FIXED', 'PERCENTAGE', 'DISTANCE', 'MIXED') or not re.fullmatch('[A-Z]{3}', currency):
        raise ValueError('Invalid delivery rule')
    fields = ('base_fee', 'percentage', 'included_km', 'per_extra_km', 'minimum_fee', 'maximum_fee', 'maximum_km', 'free_from')
    values = {}
    for field in fields:
        value = rule.get(field)
        if value is not None:
            if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', str(value)): raise ValueError('Invalid rule number')
            values[field] = amount(value)
    if 'minimum_fee' in values and 'maximum_fee' in values and values['minimum_fee'] > values['maximum_fee']:
        raise ValueError('Minimum fee exceeds maximum fee')
    if 'maximum_km' in values and distance > values['maximum_km']:
        return {'eligible': False, 'reason': 'OUTSIDE_MAXIMUM_DISTANCE', 'currency': currency,
                'distance_km': distance, 'maximum_km': values['maximum_km']}
    fee = Decimal(0)
    if kind != 'FREE' and not ('free_from' in values and subtotal >= values['free_from']):
        fee = values.get('base_fee', Decimal(0))
        if kind in ('PERCENTAGE', 'MIXED'): fee += subtotal * values.get('percentage', Decimal(0)) / 100
        if kind in ('DISTANCE', 'MIXED'): fee += max(Decimal(0), distance - values.get('included_km', Decimal(0))) * values.get('per_extra_km', Decimal(0))
        if 'minimum_fee' in values: fee = max(fee, values['minimum_fee'])
        if 'maximum_fee' in values: fee = min(fee, values['maximum_fee'])
    return {'eligible': True, 'currency': currency, 'distance_km': distance, 'subtotal': rounded(subtotal), 'fee': rounded(fee)}


def coordinates(location):
    if not isinstance(location, dict): raise ValueError('Geocoded location required')
    values = []
    for field, bound in [('latitude', 90), ('longitude', 180)]:
        value = location.get(field)
        if isinstance(value, bool) or not isinstance(value, (int, Decimal)): raise ValueError('Numeric coordinates required')
        if not Decimal(value).is_finite() or not -bound <= value <= bound: raise ValueError('Invalid coordinates')
        values.append(math.radians(float(value)))
    return values


class DeliveryPlanner:
    def __init__(self, storage): self.storage = storage

    def _pricing(self, store, node_id, method_id, destination, subtotal):
        publication_key = {'tenant_id': self.storage.scope.tenant_id, 'empresa_id': self.storage.scope.company_id,
                           'tienda_id': store['id'], 'metodo_id': str(method_id), 'nodo_id': str(node_id)}
        publication = self.storage.get('ventas_digitales.tienda_metodos_entrega', publication_key)
        method = self.storage.get('transporte.metodos_entrega', {'id': str(method_id)})
        node = self.storage.get('operaciones.nodos', {'id': str(node_id)})
        if (publication is None or not publication['habilitado'] or method is None or not method['activo']
                or node is None or node['estado'] != 'ACTIVE' or not node['acepta_pedidos']):
            raise StorageConflict('Delivery method unavailable')
        configuration = {**method['configuracion'], **publication['configuracion']}
        if method['tipo'] == 'EXTERNAL_CARRIER':
            connected(self.storage, method['id'])
        currency = (store['configuracion'].get('currency') or 'USD').upper()
        rules = configuration.get('pricing_rules') or []
        rule = {'kind': 'FREE', 'currency': currency} if method['tipo'] == 'PICKUP' else dict(rules[0]) if rules else {'kind': 'FREE', 'currency': currency}
        rule['currency'] = (rule.get('currency') or currency).upper()
        distance = Decimal(0)
        if rule.get('kind') in ('DISTANCE', 'MIXED'):
            lat1, lon1 = coordinates(node['ubicacion']); lat2, lon2 = coordinates(destination)
            haversine = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
            distance = rounded(Decimal(str(6371*2*math.asin(math.sqrt(min(1,max(0,haversine)))))), 3)
        # Do not invent an exchange rate; a subsequent candidate will port dated rate selection.
        if rule.get('kind', 'FREE') != 'FREE' and rule['currency'] != currency:
            raise StorageConflict('Delivery currency conversion conformance pending')
        quote = calculate(rule, subtotal, distance)
        quote['currency'] = currency
        quote.update(method_id=method['id'], method_type=method['tipo'], method_name=method['nombre'], rule=rule)
        return quote, publication_key, publication, method, node, configuration

    def quote(self, store, node_id, method_id, destination, subtotal):
        pricing = self._pricing(store, node_id, method_id, destination, subtotal)
        return pricing[0]

    def __call__(self, store, node_id, method_id, destination, subtotal):
        quote, publication_key, publication, method, node, configuration = self._pricing(
            store, node_id, method_id, destination, subtotal)
        if not quote['eligible']: raise StorageConflict('Outside delivery coverage')
        branch = self.storage.get('organizacion.branches', {'id': str(node_id)})
        if branch is None: raise StorageConflict('Delivery branch unavailable')
        guards = [Mutation('ventas_digitales.tienda_metodos_entrega', publication_key, publication, publication),
                  Mutation('transporte.metodos_entrega', {'id': method['id']}, method, method),
                  Mutation('operaciones.nodos', {'id': node['id']}, node, node),
                  Mutation('organizacion.branches', {'id': branch['id']}, branch, branch)]
        if method['tipo'] == 'EXTERNAL_CARRIER':
            guards.extend(connected(self.storage, method['id']))
        snapshot = dict(destination)
        if method['tipo'] == 'PICKUP':
            location = node['ubicacion']
            coordinates(location)
            if not isinstance(location.get('address'), str) or not 5 <= len(location['address'].strip()) <= 500:
                raise ValueError('Pickup location unavailable')
            snapshot = {'kind': 'PICKUP', 'methodId': method['id'], 'methodName': method['nombre'],
                        'nodeId': node['id'], 'nodeName': branch['name'], 'pickupLocation': location}
        else:
            if not isinstance(destination, dict) or not isinstance(destination.get('address'), str) or not 1 <= len(destination['address'].strip()) <= 300:
                raise ValueError('Delivery address required')
            coordinates(destination)
        return {'snapshot': snapshot, 'method_snapshot': {'id': method['id'], 'type': method['tipo'], 'name': method['nombre'],
                  'description': method['descripcion'], 'node_id': node['id'], 'configuration': configuration},
                'fee': quote['fee'], 'quote': quote, 'guards': guards}
