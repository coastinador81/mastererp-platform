import copy
import unittest
from decimal import Decimal
from types import SimpleNamespace
from standard_serverless.store import StorageConflict
from tenant_security.http import HttpError
from ecommerce_api.dynamo_public import PublicEcommerceProjection


class Store:
    def __init__(self):
        self.data={
          'ventas_digitales.tiendas':[{'id':'store','dominio':'salascorreia.pt','estado':'ACTIVE','nodo_id':'node','nombre':'Salas','marca':{},'configuracion':{'currency':'EUR'},'modulos':[]}],
          'operaciones.nodos':[{'id':'node','estado':'ACTIVE','acepta_pedidos':True,'tarifa_entrega':Decimal('2')}],
          'organizacion.branches':[{'id':'node','name':'Store'}],
          'catalogo.categorias':[{'slug':'test','nombre':'Test','orden':1,'estado':'ACTIVE','imagen_url':None}],
          'catalogo.productos':[{'id':'p','nombre':'Product','descripcion':'Description','precio':Decimal('0.01'),'imagen_url':None,'categoria_ref':'test','atributos':{},'estado':'ACTIVE'}],
          'catalogo.inventarios':[{'producto_id':'p','nodo_id':'node','ventas_habilitadas':True,'existencia':Decimal('3'),'reservado':Decimal('2')}]}
    def query(self,table):return copy.deepcopy(self.data.get(table,[]))


class PublicTests(unittest.TestCase):
    def setUp(self):self.store=Store();self.service=PublicEcommerceProjection(self.store)
    def test_current_stock_price_and_legacy_shape(self):
        result=self.service.public_catalog('salascorreia.pt',10)
        self.assertEqual(result['products'][0]['available'],Decimal('1'))
        self.assertEqual(result['products'][0]['price'],Decimal('0.01'))
        self.assertEqual(result['store']['configuration']['deliveryFee'],2)
        self.assertNotIn('precio',result['products'][0])
    def test_unknown_domain_node_and_bad_pagination_rejected(self):
        for domain,limit,node,offset in [('other',10,None,0),('salascorreia.pt',10,'other',0),('salascorreia.pt',True,None,0),('salascorreia.pt',10,None,-1)]:
            with self.assertRaises(HttpError):self.service.public_catalog(domain,limit,node,offset)
    def test_disabled_stock_hides_product_missing_stock_returns_zero(self):
        self.store.data['catalogo.inventarios'][0]['ventas_habilitadas']=False
        self.assertEqual(self.service.public_catalog('salascorreia.pt',10)['products'],[])
        self.store.data['catalogo.inventarios']=[]
        self.assertEqual(self.service.public_catalog('salascorreia.pt',10)['products'][0]['available'],0)
    def test_provider_or_exchange_rate_gaps_fail_explicitly(self):
        configuration=self.store.data['ventas_digitales.tiendas'][0]['configuracion']
        configuration['paymentProviders']={'paypal':{'enabled':True}}
        with self.assertRaises(HttpError):self.service.public_catalog('salascorreia.pt',10)
        configuration.clear();configuration['currency']='VES'
        with self.assertRaises(HttpError):self.service.public_catalog('salascorreia.pt',10)
    def test_public_quote_can_precede_address_and_preserves_outside_coverage(self):
        self.store.scope = SimpleNamespace(tenant_id='tenant', company_id='company')
        def get(table, key):
            return next((row for row in self.store.query(table)
                         if all(row.get(field) == value for field, value in key.items())), None)
        self.store.get = get
        publication = dict(tenant_id='tenant', empresa_id='company', tienda_id='store',
                           metodo_id='method', nodo_id='node', habilitado=True, configuracion={})
        method = dict(id='method', tipo='PICKUP', activo=True, nombre='Pickup', configuracion={})
        self.store.data['ventas_digitales.tienda_metodos_entrega'] = [publication]
        self.store.data['transporte.metodos_entrega'] = [method]
        quote = self.service.delivery_quote('salascorreia.pt', 'node', 'method', Decimal('2.15'), {})
        self.assertEqual((quote['method_type'], quote['fee'], quote['currency']), ('PICKUP', 0, 'EUR'))
        method.update(tipo='DELIVERY', configuracion={'pricing_rules': [{'kind':'DISTANCE','maximum_km':1}]})
        self.store.data['operaciones.nodos'][0]['ubicacion'] = {'latitude':0,'longitude':0}
        destination = {'latitude':1,'longitude':0}
        quote = self.service.delivery_quote('salascorreia.pt', 'node', 'method', 2, destination)
        self.assertFalse(quote['eligible'])
        self.assertEqual(quote['reason'], 'OUTSIDE_MAXIMUM_DISTANCE')
        publication['habilitado'] = False
        with self.assertRaises(StorageConflict):
            self.service.delivery_quote('salascorreia.pt', 'node', 'method', 2, destination)

    def test_delivery_requires_publication_and_never_exposes_internal_config(self):
        self.store.data['transporte.metodos_entrega']=[{'id':'method','activo':True,'tipo':'PICKUP','nombre':'Pickup','descripcion':'Test','prioridad':1,'configuracion':{'internal':'private','public':'value'}}]
        self.assertEqual(self.service.public_delivery_methods('salascorreia.pt','node'),[])
        self.store.data['ventas_digitales.tienda_metodos_entrega']=[{'tienda_id':'store','nodo_id':'node','metodo_id':'method','habilitado':True,'orden':1,'predeterminado':True,'configuracion':{}}]
        result=self.service.public_delivery_methods('salascorreia.pt','node')
        self.assertEqual(result[0]['configuration'],{'public':'value'})


if __name__=='__main__':unittest.main()
