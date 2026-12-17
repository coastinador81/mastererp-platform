import copy
from decimal import Decimal
from types import SimpleNamespace
import unittest
from standard_serverless.inventory import ReservationPlanner
from standard_serverless import StorageConflict

TENANT='00000000-0000-0000-0000-000000000001'
COMPANY='00000000-0000-0000-0000-000000000002'
NODE='00000000-0000-0000-0000-000000000003'
PRODUCT='00000000-0000-0000-0000-000000000004'


class Stock:
    scope=SimpleNamespace(tenant_id=TENANT,company_id=COMPANY)
    def __init__(self):
        self.row={'tenant_id':TENANT,'empresa_id':COMPANY,'nodo_id':NODE,'producto_id':PRODUCT,
                  'existencia':Decimal('1'),'reservado':Decimal('0'),'disponible':Decimal('1'),
                  'ventas_habilitadas':True,'version':1}
    def get(self,table,key):
        if all(self.row.get(k)==v for k,v in key.items()):return copy.deepcopy(self.row)
    def commit(self,mutations):
        for mutation in mutations:
            if mutation.before!=self.row:raise StorageConflict('Concurrent reservation')
        self.row=copy.deepcopy(mutations[0].after)


class ReservationTests(unittest.TestCase):
    def test_competing_last_unit_only_one_conditional_commit_succeeds(self):
        stock=Stock();planner=ReservationPlanner(stock)
        first,_=planner.reserve(NODE,[(PRODUCT,'1')])
        second,_=planner.reserve(NODE,[(PRODUCT,'1')])
        stock.commit(first)
        with self.assertRaises(StorageConflict):stock.commit(second)
        self.assertEqual(stock.row['reservado'],Decimal('1'))
        self.assertEqual(stock.row['disponible'],Decimal('0'))
    def test_duplicate_cart_lines_aggregate_before_stock_check(self):
        stock=Stock();planner=ReservationPlanner(stock)
        mutations,lines=planner.reserve(NODE,[(PRODUCT,'0.4'),(PRODUCT,'0.6')])
        self.assertEqual(len(mutations),1)
        self.assertEqual(lines[0]['quantity'],Decimal('1'))
        with self.assertRaises(StorageConflict):planner.reserve(NODE,[(PRODUCT,'0.6'),(PRODUCT,'0.6')])
    def test_cancel_releases_and_delivery_consumes_exact_reservation(self):
        for consume in [False,True]:
            stock=Stock();planner=ReservationPlanner(stock)
            reserve,_=planner.reserve(NODE,[(PRODUCT,'0.25')]);stock.commit(reserve)
            stock.commit(planner.finish(NODE,[(PRODUCT,'0.25')],commit=consume))
            self.assertEqual(stock.row['reservado'],0)
            self.assertEqual(stock.row['existencia'],Decimal('0.75') if consume else Decimal('1'))
    def test_invalid_quantities_or_other_node_rejected(self):
        planner=ReservationPlanner(Stock())
        for value in [True,0.1,'NaN','-1','0','0.0000001']:
            with self.assertRaises(ValueError):planner.reserve(NODE,[(PRODUCT,value)])
        with self.assertRaises(StorageConflict):planner.reserve(COMPANY,[(PRODUCT,'1')])


if __name__=='__main__':unittest.main()
