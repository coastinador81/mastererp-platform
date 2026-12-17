from datetime import datetime, timedelta, timezone
from hashlib import sha256
from unittest import TestCase
from uuid import uuid4

from ecommerce_api import dynamo_invitations as invitations
from ecommerce_api.dynamo_public import PublicEcommerceProjection
from ecommerce_api.storefront_repository import StorefrontRepository
from standard_serverless.admin import AdminContext
from standard_serverless.store import StorageConflict
from test_dynamo_customer import ACTOR, COMPANY, MemoryStore


class InvitationTests(TestCase):
    def setUp(self):
        self.storage = MemoryStore()
        self.projection = PublicEcommerceProjection(self.storage)
        self.store = str(uuid4())
        self.customer = str(uuid4())
        self.storage.rows['ventas_digitales.tiendas'][0]['id'] = self.store
        self.storage.rows['administracion.perfiles_tercero'] = [
            {'id':str(uuid4()), 'tercero_id':self.customer, 'rol':'cliente'}]
        self.admin = AdminContext(self.storage, ACTOR, str(uuid4()), lambda *_: True)
        self.token = uuid4().hex
        self.actor = str(uuid4())
        self.portal = StorefrontRepository(self.projection, self.actor, str(uuid4()), None)
        invitations.create(self.admin, COMPANY, self.store, self.customer,
                           sha256(self.token.encode()).hexdigest(), datetime.now(timezone.utc) + timedelta(days=1))

    def read(self):
        return invitations.invitation(self.projection, 'salascorreia.pt', self.token)

    def test_claim_replay_and_other_buyer(self):
        self.assertFalse(invitations.redeem(self.portal, self.actor, self.read())['replayed'])
        self.assertTrue(invitations.redeem(self.portal, self.actor, self.read())['replayed'])
        with self.assertRaises(StorageConflict):
            invitations.redeem(self.portal, ACTOR, self.read())
        self.assertEqual(len(self.storage.commits), 2)

    def test_expired_invitation_cannot_link_customer(self):
        self.storage.rows[invitations.TABLE][0]['expira_en'] = '2000-01-01T00:00:00Z'
        with self.assertRaises(PermissionError):
            self.read()
        self.assertEqual(len(self.storage.commits), 1)
