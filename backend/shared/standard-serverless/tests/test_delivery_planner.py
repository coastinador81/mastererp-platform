from decimal import Decimal
from types import SimpleNamespace
import unittest
from standard_serverless.delivery import DeliveryPlanner
from standard_serverless import StorageConflict

NODE='node';METHOD='method'


class Store:
    scope=SimpleNamespace(tenant_id='tenant',company_id='company')
    def __init__(self):
        self.rows={
        'ventas_digitales.tienda_metodos_entrega':{'tenant_id':'tenant','empresa_id':'company','tienda_id':'store','metodo_id':METHOD,'nodo_id':NODE,'habilitado':True,'configuracion':{}},
        'transporte.metodos_entrega':{'id':METHOD,'tipo':'PICKUP','activo':True,'nombre':'Pickup','descripcion':'Test','configuracion':{}},
        'operaciones.nodos':{'id':NODE,'estado':'ACTIVE','acepta_pedidos':True,'ubicacion':{'address':'Test street','latitude':Decimal('38.7'),'longitude':Decimal('-9.1')}},
        'organizacion.branches':{'id':NODE,'name':'Branch'}}
    def get(self,table,key):
        row=self.rows.get(table)
        return row if row and all(row.get(k)==v for k,v in key.items()) else None


class PlannerTests(unittest.TestCase):
    def setUp(self):self.store=Store();self.planner=DeliveryPlanner(self.store);self.shop={'id':'store','configuracion':{'currency':'EUR'}}
    def test_pickup_uses_server_location_and_free_rule_with_guards(self):
        result=self.planner(self.shop,NODE,METHOD,{'address':'Forged location'},Decimal('10'))
        self.assertEqual(result['fee'],0)
        self.assertEqual(result['snapshot']['pickupLocation']['address'],'Test street')
        self.assertEqual(len(result['guards']),4)
        self.assertTrue(all(guard.before==guard.after for guard in result['guards']))
    def test_disabled_publication_or_wrong_node_cannot_be_selected(self):
        with self.assertRaises(StorageConflict):self.planner(self.shop,'other',METHOD,{},Decimal('10'))
        self.store.rows['ventas_digitales.tienda_metodos_entrega']['habilitado']=False
        with self.assertRaises(StorageConflict):self.planner(self.shop,NODE,METHOD,{},Decimal('10'))
    def test_delivery_uses_published_pricing_override_and_coordinates(self):
        self.store.rows['transporte.metodos_entrega'].update(tipo='DELIVERY',configuracion={'pricing_rules':[{'kind':'FIXED','currency':'EUR','base_fee':'5'}]})
        self.store.rows['ventas_digitales.tienda_metodos_entrega']['configuracion']={'pricing_rules':[{'kind':'FIXED','currency':'EUR','base_fee':'2'}]}
        result=self.planner(self.shop,NODE,METHOD,{'address':'Test destination','latitude':Decimal('38.8'),'longitude':Decimal('-9.2')},Decimal('10'))
        self.assertEqual(result['fee'],Decimal('2.00'))
    def test_distance_rule_rejects_outside_maximum(self):
        self.store.rows['transporte.metodos_entrega'].update(tipo='DELIVERY',configuracion={'pricing_rules':[{'kind':'DISTANCE','currency':'EUR','maximum_km':'1','per_extra_km':'2'}]})
        with self.assertRaises(StorageConflict):self.planner(self.shop,NODE,METHOD,{'address':'Far destination','latitude':Decimal('40'),'longitude':Decimal('-9')},Decimal('10'))
