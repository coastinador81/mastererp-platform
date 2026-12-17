from decimal import Decimal
import unittest
from standard_serverless.delivery import calculate, coordinates


class DeliveryTests(unittest.TestCase):
    def test_percentage_distance_mixed_and_rounding(self):
        self.assertEqual(calculate({'kind':'PERCENTAGE','base_fee':'1','percentage':'2.5'},'10','0')['fee'],Decimal('1.25'))
        self.assertEqual(calculate({'kind':'DISTANCE','included_km':'2','per_extra_km':'1.25'},'10','3')['fee'],Decimal('1.25'))
        self.assertEqual(calculate({'kind':'MIXED','base_fee':'1','percentage':'10','per_extra_km':'2'},'10','2')['fee'],Decimal('6.00'))
        self.assertEqual(calculate({'kind':'FIXED','base_fee':'1.005'},'10','0')['fee'],Decimal('1.01'))
    def test_threshold_minimum_maximum_and_coverage(self):
        self.assertEqual(calculate({'kind':'FIXED','base_fee':'1','minimum_fee':'2'},'10','0')['fee'],2)
        self.assertEqual(calculate({'kind':'FIXED','base_fee':'10','maximum_fee':'2'},'10','0')['fee'],2)
        self.assertEqual(calculate({'kind':'FIXED','base_fee':'10','free_from':'10'},'10','0')['fee'],0)
        self.assertFalse(calculate({'kind':'FREE','maximum_km':'2'},'10','3')['eligible'])
    def test_invalid_rules_and_coordinates_fail_closed(self):
        for rule in [{'kind':'OTHER'},{'base_fee':'-1'},{'base_fee':True},{'minimum_fee':'3','maximum_fee':'2'}]:
            with self.assertRaises(ValueError):calculate(rule,'10','0')
        for location in [{},{'latitude':True,'longitude':0},{'latitude':Decimal('NaN'),'longitude':0},{'latitude':91,'longitude':0}]:
            with self.assertRaises(ValueError):coordinates(location)
