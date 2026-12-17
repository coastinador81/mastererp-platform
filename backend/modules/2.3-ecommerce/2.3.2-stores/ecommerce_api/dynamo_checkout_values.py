"""Checkout value planners matching existing SQL contracts, without committing data."""
from copy import deepcopy
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import re
from uuid import UUID
from tenant_security.http import HttpError


def invalid(message):
    raise HttpError(400, message, code='invalid_request')


def price_lines(storage, requested):
    if not isinstance(requested, list) or not requested: invalid('Checkout items required')
    grouped = {}
    for item in requested:
        if not isinstance(item, dict) or not {'product_id', 'quantity'} <= set(item): invalid('Invalid checkout item')
        try:
            identifier = str(UUID(str(item['product_id'])))
            if isinstance(item['quantity'], (float, bool)): invalid('Exact decimal quantity required')
            quantity = Decimal(item['quantity'])
        except (ValueError, TypeError, InvalidOperation): invalid('Invalid checkout quantity')
        if not quantity.is_finite() or quantity <= 0 or quantity.as_tuple().exponent < -6: invalid('Invalid checkout quantity')
        variant = item.get('variant_key') or None
        if variant is not None and not isinstance(variant, str): invalid('Invalid variant key')
        key = (identifier, variant)
        grouped[key] = grouped.get(key, Decimal(0)) + quantity
    result = []
    for (identifier, variant_key), quantity in sorted(grouped.items(), key=lambda pair: (pair[0][0], pair[0][1] or '')):
        product = storage.get('catalogo.productos', {'id': identifier})
        if product is None or product['estado'] != 'ACTIVE': invalid('Product unavailable')
        variants = product.get('atributos', {}).get('_catalog', {}).get('variants', [])
        if not isinstance(variants, list): variants = []
        variant = next((row for row in variants if row.get('key') == variant_key and row.get('active', True)), None) if variant_key else None
        if variants and variant is None or not variants and variant_key is not None: invalid('Presentation unavailable')
        delta = Decimal(0)
        if variant is not None:
            if isinstance(variant.get('price_delta', 0), (bool, float)): invalid('Invalid variant price')
            try: delta = Decimal(str(variant.get('price_delta', 0)))
            except InvalidOperation: invalid('Invalid variant price')
        price = product['precio'] + delta
        if not price.is_finite() or price <= 0: invalid('Invalid product price')
        result.append({'product_id': identifier, 'product_name': product['nombre'], 'quantity': quantity,
                       'unit_price': price, 'subtotal': quantity * price, 'variant_key': variant_key, 'variant': deepcopy(variant), '_source_product': deepcopy(product)})
    return result


def settle(storage, currency, lines, delivery_fee, reference=None):
    reference = reference if reference is not None else storage.get('catalogo.monedas', {'codigo': currency})
    if reference is None: invalid('Currency precision unavailable')
    precision = int(reference['decimales'])
    if not 0 <= precision <= 6 or isinstance(delivery_fee, (float, bool)): invalid('Invalid settlement')
    fee = Decimal(delivery_fee)
    if not fee.is_finite() or fee < 0: invalid('Invalid delivery amount')
    unit = Decimal(1).scaleb(-precision)
    subtotal = sum((row['subtotal'] for row in lines), Decimal(0)).quantize(unit, rounding=ROUND_HALF_UP)
    fee = fee.quantize(unit, rounding=ROUND_HALF_UP)
    return {'currency': currency, 'subtotal': subtotal, 'delivery_fee': fee, 'total': subtotal + fee}


def payment_snapshot(configuration, payment, pickup=False, *, stripe_environment="test"):
    if not isinstance(payment, dict): invalid('Payment required')
    method, reference = payment.get('method'), payment.get('reference')
    flags, details = configuration.get('payments', {}), configuration.get('paymentDetails', {})
    if method == 'cash':
        if flags.get('efectivo', True) is False and flags.get('al-recibir', True) is False: invalid('Payment unavailable')
        return {'method': method, 'status': 'PENDING_COLLECTION'}
    if method == 'pos':
        flag = 'punto-venta-retiro' if pickup else 'punto-venta-entrega'
        if flags.get(flag) is not True: invalid('Payment unavailable')
        return {'method': method, 'status': 'PENDING_COLLECTION'}
    if method == 'stripe':
        provider = configuration.get('paymentProviders', {}).get('stripe', {})
        if provider.get('enabled') is not True: invalid('Payment unavailable')
        if stripe_environment not in ('test', 'live'):
            raise HttpError(503, 'Stripe environment unavailable', code='provider_configuration_required')
        # Creating the order never declares a provider payment successful. NEXUS
        # subsequently validates the connected account and creates its attempt.
        return {'method': 'stripe', 'status': 'PENDING_PAYMENT', 'provider': 'stripe', 'environment': stripe_environment}
    if method == 'paypal':
        raise HttpError(503, 'Provider checkout conformance pending', code='serverless_contract_pending')
    if method in ('mobile', 'transfer'):
        flag = 'pago-movil' if method == 'mobile' else 'transferencia'
        recipient = details.get('mobilePayment' if method == 'mobile' else 'bankTransfer')
        if flags.get(flag) is not True or not isinstance(recipient, dict): invalid('Payment unavailable')
        if method == 'transfer' and recipient.get('schemaVersion') == 2:
            if (not isinstance(recipient.get('accountHolder'), str) or not 2 <= len(recipient['accountHolder'].strip()) <= 120
                    or not isinstance(recipient.get('accountDetails'), str) or not 5 <= len(recipient['accountDetails'].strip()) <= 1500
                    or not isinstance(recipient.get('bankAddress'), str) or len(recipient['bankAddress']) > 500
                    or not isinstance(recipient.get('customerInformation'), str) or len(recipient['customerInformation']) > 1000
                    or type(recipient.get('showOnConfirmation')) is not bool
                    or reference is not None and (not isinstance(reference, str) or len(reference) > 80)):
                invalid('Invalid international transfer')
            return {'method': method, 'format': 'bank-transfer-v2', 'status': 'PENDING_VERIFICATION',
                    'reference': reference, 'recipient': deepcopy(recipient)}
        if not isinstance(reference, str) or not re.fullmatch(r'[0-9]{4,40}', reference): invalid('Payment reference required')
        if (len(str(recipient.get('document', ''))) < 4 or len(str(recipient.get('bankCode', ''))) < 3
                or method == 'mobile' and len(str(recipient.get('phone', ''))) < 7
                or method == 'transfer' and len(str(recipient.get('accountNumber', ''))) < 8): invalid('Payment unavailable')
        return {'method': method, 'status': 'PENDING_VERIFICATION', 'reference': reference, 'recipient': deepcopy(recipient)}
    if method != 'custom': invalid('Unknown payment method')
    custom = next((row for row in details.get('customMethods', []) if row.get('id') == payment.get('methodId') and row.get('enabled')), None)
    if custom is None or not isinstance(custom.get('name'), str) or not custom['name'].strip() or not isinstance(custom.get('instructions'), str) or not custom['instructions'].strip(): invalid('Payment unavailable')
    reference_format = custom.get('referenceFormat', 'numeric')
    pattern = r'[0-9]{4,40}' if reference_format == 'numeric' else r'[A-Za-z0-9][A-Za-z0-9 ._/-]{3,39}'
    if reference_format not in ('numeric', 'text') or not isinstance(reference, str) or not re.fullmatch(pattern, reference): invalid('Invalid manual reference')
    definitions, values = custom.get('fields', []), payment.get('fields', {})
    if not isinstance(definitions, list) or len(definitions) > 5 or not isinstance(values, dict) or len(values) > 5: invalid('Invalid manual fields')
    seen = set()
    for field in definitions:
        if not isinstance(field, dict): invalid('Invalid field definition')
        identifier = field.get('id')
        if (not isinstance(identifier, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,29}', identifier) or identifier in seen
                or not isinstance(field.get('label'), str) or not 2 <= len(field['label'].strip()) <= 60
                or field.get('type') not in ('text', 'tel') or type(field.get('required')) is not bool): invalid('Invalid field definition')
        seen.add(identifier)
        value = values.get(identifier, '')
        if (not isinstance(value, str) or len(value) > 120 or any(ord(char) < 32 or ord(char) == 127 for char in value)
                or field['required'] and not value.strip()
                or field['type'] == 'tel' and value.strip() and not re.fullmatch(r'\+[1-9][0-9]{6,14}', value.strip())): invalid('Invalid manual field')
    if set(values) - seen: invalid('Unknown manual field')
    return {'method': method, 'methodId': custom['id'], 'name': custom['name'].strip(), 'instructions': custom['instructions'].strip(),
            'status': 'PENDING_VERIFICATION', 'reference': reference, 'fields': deepcopy(values),
            'fieldDefinitions': deepcopy(definitions), 'referenceFormat': reference_format}
