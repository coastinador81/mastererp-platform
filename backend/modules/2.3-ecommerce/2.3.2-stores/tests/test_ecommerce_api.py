import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock
from unittest.mock import patch

from ecommerce_api.handler import HttpError, _checkout, _claim, _customer_portal, _database_failure, _declared_exchange_rate, _public_delivery_quote, _request, _validate_company_profile, _validate_customer_profile, _validate_discovery_configuration, _validate_payment_configuration, _validate_store_branding, _verified_profile, lambda_handler
from ecommerce_api.repository import EcommerceRepository


class EcommerceApiTest(unittest.TestCase):
    def test_store_support_whatsapp_requires_a_real_international_number(self):
        changes = {"configuration": {"customerSupport": {"whatsapp": "+351 912345678"}}}
        _validate_payment_configuration(changes)
        self.assertEqual(changes["configuration"]["customerSupport"]["whatsapp"], "+351912345678")
        _validate_payment_configuration({"configuration": {"customerSupport": {"whatsapp": None}}})
        for value in ["https://wa.me/351912345678", "912345678", "+351123", 123]:
            with self.assertRaises(HttpError) as raised:
                _validate_payment_configuration({"configuration": {"customerSupport": {"whatsapp": value}}})
            self.assertEqual(raised.exception.code, "invalid_store_contact")

    NODE_ID = "00000000-0000-0000-0000-000000000010"

    def test_pickup_quote_reports_the_currency_actually_used(self):
        repository = Mock()
        repository.delivery_quote.return_value = {
            "method_type": "PICKUP", "fee": 0, "currency": "USD",
            "rule": {"kind": "FREE", "currency": "VES"},
        }
        quote = _public_delivery_quote(repository, "shop", self.NODE_ID, "method", 10, {})
        self.assertEqual(quote["fee"], 0)
        self.assertEqual(quote["rule"], {"kind": "FREE", "currency": "USD"})

    def test_distance_quote_rejects_null_distance_but_accepts_zero(self):
        repository = Mock()
        quote = {"method_type": "OWN_DELIVERY", "rule": {"kind": "DISTANCE"}, "distance_km": None}
        repository.delivery_quote.return_value = quote
        with self.assertRaises(HttpError) as raised:
            _public_delivery_quote(repository, "shop", self.NODE_ID, "method", 10, {})
        self.assertEqual(raised.exception.code, "invalid_delivery_address")
        quote["distance_km"] = 0
        self.assertEqual(_public_delivery_quote(repository, "shop", self.NODE_ID, "method", 10, {}), quote)

    def test_reported_payment_reference_conflict_is_specific(self):
        error = SimpleNamespace(sqlstate="23505", diag=SimpleNamespace(
            constraint_name="referencias_pago_reportadas_pkey"))
        self.assertEqual(_database_failure(error), (409, "duplicate_payment_reference",
            "Esta referencia de pago ya fue utilizada en otro pedido."))

    def test_missing_identity_is_rejected_before_tenant_parsing(self):
        event = {"requestContext": {"http": {"method": "GET", "path": "/v1/companies/x/stores"}}}
        with patch.dict("sys.modules", {"tenant_security.db": SimpleNamespace(db_connection=None)}):
            self.assertEqual(lambda_handler(event, None)["statusCode"], 401)

    def test_scheduled_rate_is_validated_and_persisted_without_browser_identity(self):
        today = datetime.now(timezone.utc).date().isoformat()
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {
            "base": "USD", "quote": "VES", "rate": "916.64770000",
            "source": "bcv.today", "effectiveDate": today}}
        manager = Mock()
        manager.__enter__ = Mock(return_value=connection)
        manager.__exit__ = Mock(return_value=False)
        event = {"source": "mastererp.exchange-rates", "detail-type": "ExchangeRateRefresh",
                 "detail": {"rate": "916.6477", "source": "bcv.today", "effectiveDate": today}}
        with patch.dict("sys.modules", {"tenant_security.db": SimpleNamespace(db_connection=Mock(return_value=manager))}):
            response = lambda_handler(event, None)
        self.assertEqual(response["statusCode"], 200)
        self.assertIn("catalogo.tasa_cambio_guardar", connection.execute.call_args.args[0])

    def test_public_catalog_uses_host(self):
        repository = Mock()
        repository.public_catalog.return_value = {"products": []}
        event = {"headers": {"host": "shop.example.test"}, "requestContext": {"http": {"method": "GET"}}}
        self.assertEqual(_request(event, repository, public=True), (200, {"products": []}))
        repository.public_catalog.assert_called_once_with("shop.example.test", 100, None)

    def test_public_catalog_projects_the_canonical_database_rate(self):
        connection = Mock()
        connection.execute.side_effect = [
            Mock(fetchone=Mock(return_value={"value": {"store": {"configuration": {"currency": "VES"}}, "products": []}})),
            Mock(fetchone=Mock(return_value={"value": {"base": "USD", "quote": "VES", "rate": 916.6477,
                                                       "source": "bcv.today", "effectiveDate": "2026-11-18"}})),
        ]
        catalog = EcommerceRepository(connection).public_catalog("shop.example.test", 100)
        self.assertEqual(catalog["store"]["configuration"]["exchangeRate"]["rate"], 916.6477)

    def test_public_catalog_does_not_project_ves_rate_to_eur_store(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {
            "store": {"configuration": {"currency": "EUR"}}, "products": []}}
        catalog = EcommerceRepository(connection).public_catalog("shop.example.test", 100)
        self.assertNotIn("exchangeRate", catalog["store"]["configuration"])
        self.assertEqual(connection.execute.call_count, 1)

    def test_create_requires_store_identity(self):
        event = {"requestContext": {"http": {"method": "POST"}}, "pathParameters": {"company_id": "00000000-0000-0000-0000-000000000001"}, "body": "{}"}
        with self.assertRaises(HttpError):
            _request(event, Mock())

    def test_delete_store_requires_version_and_exact_confirmation_contract(self):
        repository = Mock()
        repository.delete_draft.return_value = {"id": "00000000-0000-0000-0000-000000000002",
                                                 "deleted": True}
        company_id = "00000000-0000-0000-0000-000000000001"
        store_id = "00000000-0000-0000-0000-000000000002"
        event = {"requestContext": {"http": {"method": "DELETE"}}, "pathParameters": {
            "company_id": company_id, "store_id": store_id},
            "body": '{"version":3,"confirmation":"TuMandaito Chacao"}'}
        status, body = _request(event, repository)
        self.assertEqual((status, body["deleted"]), (200, True))
        repository.delete_draft.assert_called_once_with(
            company_id, store_id, 3, "TuMandaito Chacao")
        for body in ('{}', '{"version":3}',
                     '{"version":0,"confirmation":"TuMandaito Chacao"}',
                     '{"version":3,"confirmation":""}'):
            event["body"] = body
            with self.assertRaises(HttpError):
                _request(event, Mock())

    def test_store_activity_conflict_is_specific(self):
        error = SimpleNamespace(sqlstate="55000", diag=SimpleNamespace(constraint_name=None))
        status, code, _detail = _database_failure(error)
        self.assertEqual((status, code), (409, "store_not_empty"))

    def test_store_domain_lifecycle_is_scoped_and_validated(self):
        repository = Mock()
        repository.domains.return_value = [{"domain": "chacao.tumandaito.com",
                                             "status": "DNS_PENDING"}]
        repository.request_domain.return_value = repository.domains.return_value[0]
        company_id = "00000000-0000-0000-0000-000000000001"
        store_id = "00000000-0000-0000-0000-000000000002"
        path = f"/v1/companies/{company_id}/stores/{store_id}/domains"
        event = {"requestContext": {"http": {"method": "GET", "path": path}},
                 "pathParameters": {"company_id": company_id, "store_id": store_id}}
        self.assertEqual(_request(event, repository)[1]["items"][0]["status"], "DNS_PENDING")
        repository.domains.assert_called_once_with(company_id, store_id)
        event["requestContext"]["http"]["method"] = "PUT"
        event["body"] = ('{"domain":"chacao.tumandaito.com",'
                         '"type":"MANAGED_SUBDOMAIN","version":2}')
        self.assertEqual(_request(event, repository)[0], 200)
        repository.request_domain.assert_called_once_with(
            company_id, store_id, "chacao.tumandaito.com", "MANAGED_SUBDOMAIN", 2)
        event["body"] = ('{"domain":"HTTPS://CHACAO.TUMANDAITO.COM",'
                         '"type":"MANAGED_SUBDOMAIN","version":2}')
        with self.assertRaises(HttpError):
            _request(event, Mock())

    def test_payment_configuration_requires_valid_backend_recipients(self):
        valid = {"configuration": {"payments": {"pago-movil": True}, "paymentDetails": {
            "mobilePayment": {"document": "V12345678", "phone": "04121234567", "bankCode": "0102"},
            "bankTransfer": None}}}
        self.assertIsNone(_validate_payment_configuration(valid))
        invalid = {"configuration": {"payments": {"pago-movil": True}, "paymentDetails": {
            "mobilePayment": {"document": "invalid", "phone": "123", "bankCode": "1"}}}}
        with self.assertRaises(HttpError):
            _validate_payment_configuration(invalid)

    def test_payment_provider_configuration_is_exact(self):
        self.assertIsNone(_validate_payment_configuration({"configuration": {
            "paymentProviders": {"stripe": {"enabled": True, "methods": {
                "card": True, "link": True, "mb_way": False, "multibanco": True}}}}}))
        self.assertIsNone(_validate_payment_configuration({"configuration": {
            "paymentProviders": {"stripe": {"enabled": False, "methods": {}}}}}))
        for providers in ({"paypal": {"enabled": True}},
                          {"stripe": {"enabled": "yes"}},
                          {"stripe": {"enabled": True, "secret": "no"}},
                          {"stripe": {"enabled": True, "methods": {}}},
                          {"stripe": {"enabled": True, "methods": {"mb_way": "yes"}}},
                          {"stripe": {"enabled": True, "methods": {"invalid-code": True}}},
                          {"stripe": {"enabled": True, "methods": {"card": False}}}):
            with self.assertRaises(HttpError):
                _validate_payment_configuration({"configuration": {"paymentProviders": providers}})

    def test_discovery_configuration_is_store_scoped_and_exact(self):
        valid = {"version": 1, "profile": "AUTOMOTIVE", "homeTemplate": "STANDARD",
                 "searchAliases": {"afinación": ["aceite", "filtro"]}}
        self.assertIsNone(_validate_discovery_configuration(valid))
        for discovery in ({"version": 1, "profile": "UNKNOWN"},
                          {"version": 1, "profile": "AUTOMOTIVE",
                           "homeTemplate": "GROCERY_QUICK_SHOPPING"},
                          {"version": 1, "profile": "GENERAL", "secret": "no"},
                          {"version": 1, "profile": "CUSTOM", "searchAliases": {"x": "y"}}):
            with self.assertRaises(HttpError):
                _validate_discovery_configuration(discovery)

    def test_payment_provider_publication_route_is_not_a_store_id(self):
        repository = Mock()
        repository.payment_providers.return_value = [{"provider_code": "stripe"}]
        company_id = "00000000-0000-0000-0000-000000000001"
        event = {"requestContext": {"http": {"method": "GET", "path":
                 f"/v1/companies/{company_id}/stores/payment-providers"}},
                 "pathParameters": {"company_id": company_id}}
        status, body = _request(event, repository)
        self.assertEqual(status, 200)
        self.assertEqual(body["schema_version"], "commerce-provider-publication-v1")
        repository.payment_providers.assert_called_once_with(company_id)

    def test_store_selection_is_read_and_persisted_without_parsing_reserved_path_as_uuid(self):
        repository = Mock()
        repository.selected_store.return_value = "00000000-0000-0000-0000-000000000002"
        company_id = "00000000-0000-0000-0000-000000000001"
        path = f"/v1/companies/{company_id}/stores/selection"
        event = {"requestContext": {"http": {"method": "GET", "path": path}},
                 "pathParameters": {"company_id": company_id, "store_id": "selection"}}
        self.assertEqual(_request(event, repository), (200, {
            "store_id": "00000000-0000-0000-0000-000000000002"}))
        repository.selected_store.assert_called_once_with(company_id)

        event["requestContext"]["http"]["method"] = "PUT"
        event["body"] = '{"store_id":"00000000-0000-0000-0000-000000000003"}'
        repository.select_store.return_value = "00000000-0000-0000-0000-000000000003"
        self.assertEqual(_request(event, repository)[0], 200)
        repository.select_store.assert_called_once_with(
            company_id, "00000000-0000-0000-0000-000000000003")

    def test_store_selection_types_identifiers_as_uuid_for_postgresql_function_resolution(self):
        connection = Mock()
        connection.execute.return_value.fetchone.side_effect = [
            {"value": "00000000-0000-0000-0000-000000000002"},
            {"value": "00000000-0000-0000-0000-000000000003"},
        ]
        repository = EcommerceRepository(connection)
        company_id = "00000000-0000-0000-0000-000000000001"
        store_id = "00000000-0000-0000-0000-000000000003"

        self.assertEqual(repository.selected_store(company_id),
                         "00000000-0000-0000-0000-000000000002")
        self.assertEqual(repository.select_store(company_id, store_id), store_id)

        read_sql, read_parameters = connection.execute.call_args_list[0].args
        write_sql, write_parameters = connection.execute.call_args_list[1].args
        self.assertIn("tienda_preferencia_actual(%s::uuid)", read_sql)
        self.assertEqual(read_parameters, (company_id,))
        self.assertIn("tienda_preferencia_guardar(%s::uuid,%s::uuid)", write_sql)
        self.assertEqual(write_parameters, (company_id, store_id))

    def test_company_fiscal_profile_is_exact_and_validated(self):
        valid = {"legal_name": "Empresa C.A.", "trade_name": "Empresa", "tax_identifier": "J-123",
                 "address": "Caracas", "phone": "0212-0000000", "email": "facturas@example.com",
                 "logo_url": "https://example.com/logo.png", "primary_color": "#0758b3"}
        self.assertIsNone(_validate_company_profile(valid))
        with self.assertRaises(HttpError):
            _validate_company_profile({**valid, "secret": "no"})
        with self.assertRaises(HttpError):
            _validate_company_profile({**valid, "logo_url": "http://example.com/logo.png"})

    def test_store_branding_requires_canonical_colors_and_https_logo(self):
        self.assertIsNone(_validate_store_branding({"branding": {
            "primaryColor": "#0758b3", "secondaryColor": "#ffcf5a",
            "logoUrl": "https://tienda.example/logo.webp"}}))
        for branding in (
                {"primaryColor": "green", "secondaryColor": "#ffcf5a", "logoUrl": ""},
                {"primaryColor": "#0758b3", "secondaryColor": "#ffcf5a", "logoUrl": "http://logo"},
                {"primaryColor": "#0758b3", "secondaryColor": "#ffcf5a", "extra": True}):
            with self.assertRaises(HttpError):
                _validate_store_branding({"branding": branding})

    def test_customer_profile_normalizes_optional_birth_date_before_sql(self):
        profile = _validate_customer_profile({"name": " Andrea ", "phone": "+584121234567",
                                              "birthDate": "", "photoUrl": ""})
        self.assertEqual(profile["birthDate"], None)
        self.assertEqual(profile["photoUrl"], None)
        with self.assertRaises(HttpError):
            _validate_customer_profile({"name": "Andrea", "phone": "+584121234567",
                                        "birthDate": "2026-99-99", "photoUrl": ""})
        with self.assertRaises(HttpError):
            _validate_customer_profile({"name": "Andrea", "phone": "0412", "birthDate": "", "photoUrl": ""})

    def test_customer_profile_accepts_international_phone_without_changing_identity(self):
        for entered, normalized in [("+351 (912) 345-678", "+351912345678"),
                                    ("+58 412 1234567", "+584121234567")]:
            profile = _validate_customer_profile({"name":"Andrea", "phone":entered, "birthDate":""})
            self.assertEqual(profile["phone"], normalized)
        for phone in ("912345678", "+01234567", "+351abc123", "+1234567890123456", "+12"):
            with self.assertRaises(HttpError):
                _validate_customer_profile({"name":"Andrea", "phone":phone, "birthDate":""})

    def test_logo_upload_is_scoped_to_existing_company_store(self):
        repository, media = Mock(), Mock()
        media.logo_upload_request.return_value = {"url": "https://shop.example/logo.webp", "upload": {}}
        company_id = "00000000-0000-0000-0000-000000000001"
        store_id = "00000000-0000-0000-0000-000000000002"
        event = {"requestContext": {"http": {"method": "POST", "path":
                 f"/v1/companies/{company_id}/stores/{store_id}/logo/upload-request"}},
                 "pathParameters": {"company_id": company_id, "store_id": store_id},
                 "body": '{"filename":"logo.webp","content_type":"image/webp","size":1024}'}
        self.assertEqual(_request(event, repository, media=media)[0], 201)
        repository.get.assert_called_once_with(company_id, store_id)
        media.logo_upload_request.assert_called_once_with(company_id, store_id, {
            "filename": "logo.webp", "content_type": "image/webp", "size": 1024})

    @patch("ecommerce_api.handler.secrets.token_urlsafe", return_value="x" * 43)
    def test_admin_invitation_returns_raw_token_once(self, _token):
        repository = Mock()
        repository.create_invitation.return_value = {"invitation_id": "inv-1", "expires_at": "later"}
        event = {"requestContext": {"http": {"method": "POST"}}, "pathParameters": {
            "company_id": "00000000-0000-0000-0000-000000000001",
            "store_id": "00000000-0000-0000-0000-000000000002",
            "customer_id": "00000000-0000-0000-0000-000000000003"}, "body": "{}"}
        status, body = _request(event, repository)
        self.assertEqual(status, 201)
        self.assertEqual(body["token"], "x" * 43)
        self.assertEqual(repository.create_invitation.call_args.args[3],
                         "cc0b1c2c66f3bb9fd1a081c626ba1bef62f6f96441a43be15268523776ac26a1")

    @patch("ecommerce_api.handler._verified_profile")
    def test_claim_uses_verified_profile_and_invitation(self, verify):
        verify.return_value = {"iss": "issuer", "sub": "subject", "email": "a@example.invalid"}
        repository = Mock()
        repository.claim_identity.return_value = {"customer_id": "customer", "previous_customer_id": "provisional", "relinked": True}
        event = {"body": '{"invitation_token":"0123456789abcdef0123456789abcdef"}'}
        self.assertEqual(_claim(event, repository, {"sub": "subject"}),
                         (200, {"customer_id": "customer", "previous_customer_id": "provisional", "relinked": True}))
        repository.claim_identity.assert_called_once()

    def test_claim_rejects_missing_invitation_token(self):
        with self.assertRaises(HttpError):
            _claim({"body": '{}'}, Mock(), {})

    @patch("ecommerce_api.handler._verified_profile")
    def test_checkout_forwards_only_validated_payload_and_identity(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        repository.published_exchange_rate.return_value = {"rate": 916.6477, "source": "bcv.today", "effectiveDate": datetime.now(timezone.utc).date().isoformat()}
        event = {"headers": {"Idempotency-Key": "checkout-1"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{"product_id":"p","quantity":1}],'
            '"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},"delivery_method":"realtime",'
            '"delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"cash"}')}
        self.assertEqual(_checkout(event, repository, claims), (201, {"id": "order-1"}))
        repository.checkout.assert_called_once_with(claims, unittest.mock.ANY, "checkout-1")

    def test_checkout_requires_idempotency_key(self):
        event = {"body": '{"domain":"shop","items":[{}],"delivery":{},'
                         '"delivery_method":"realtime","payment_method":"cash"}'}
        with self.assertRaises(HttpError):
            _checkout(event, Mock(), {})

    def test_checkout_rejects_delivery_without_coordinates(self):
        event = {"headers": {"Idempotency-Key": "checkout-location"}, "body": (
            '{"domain":"shop","node_id":"00000000-0000-0000-0000-000000000010","items":[{}],"delivery":{"address":"QA Street"},'
            '"delivery_method":"realtime","delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"cash"}')}
        with self.assertRaises(HttpError) as raised:
            _checkout(event, Mock(), {})
        self.assertEqual(raised.exception.code, "invalid_delivery_address")

    @patch("ecommerce_api.handler._verified_profile")
    def test_pickup_checkout_accepts_no_delivery_address(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1", "delivery_method": {"type": "PICKUP"}}
        event = {"headers": {"Idempotency-Key": "checkout-pickup"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010",'
            '"items":[{"product_id":"p","quantity":1}],"delivery":{},"delivery_method":"pickup",'
            '"delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"cash"}')}
        self.assertEqual(_checkout(event, repository, claims)[0], 201)
        self.assertEqual(repository.checkout.call_args.args[1]["delivery_method_id"],
                         "00000000-0000-0000-0000-000000000020")

    def test_pickup_checkout_rejects_invalid_method_id(self):
        event = {"headers": {"Idempotency-Key": "checkout-pickup"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010",'
            '"items":[{}],"delivery":{},"delivery_method":"pickup",'
            '"delivery_method_id":"not-a-uuid","payment_method":"cash"}')}
        with self.assertRaises(HttpError) as raised:
            _checkout(event, Mock(), {})
        self.assertEqual(raised.exception.code, "invalid_delivery_method")

    @patch("ecommerce_api.handler._verified_profile")
    def test_checkout_accepts_published_tenant_bank_rate(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        repository.published_exchange_rate.return_value = {"rate": 916.6477, "source": "bcv.today", "effectiveDate": datetime.now(timezone.utc).date().isoformat()}
        event = {"headers": {"Idempotency-Key": "checkout-mobile"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{"product_id":"p","quantity":1}],'
            '"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},"delivery_method":"realtime",'
            '"delivery_method_id":"00000000-0000-0000-0000-000000000020",'
            '"payment_method":"mobile","payment_reference":"12345678",'
            '"exchange_rate":{"rate":1,"source":"bcv.today","effectiveDate":"2026-11-18"}}')}
        self.assertEqual(_checkout(event, repository, claims)[0], 201)
        self.assertEqual(repository.checkout.call_args.args[1]["_exchange_rate"]["rate"], "916.6477")

    def test_recent_declared_bcv_rate_is_strictly_validated(self):
        today = datetime.now(timezone.utc).date().isoformat()
        self.assertEqual(_declared_exchange_rate({"rate": 916.6477, "source": "bcv.today", "effectiveDate": today}),
                         {"rate": "916.6477", "source": "bcv.today", "effectiveDate": today})
        self.assertIsNone(_declared_exchange_rate({"rate": 916.6477, "source": "other", "effectiveDate": today}))
        self.assertIsNone(_declared_exchange_rate({"rate": -1, "source": "bcv.today", "effectiveDate": today}))

    @patch("ecommerce_api.handler._verified_profile")
    def test_bank_checkout_requires_published_server_rate(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        repository.published_exchange_rate.return_value = None
        event = {"headers": {"Idempotency-Key": "checkout-bcv-outage"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010",'
            '"items":[{"product_id":"p","quantity":1}],"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},'
            '"delivery_method":"realtime","delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"mobile","payment_reference":"12345678",'
            '"payer":{"bankCode":"0102","document":"V12345678","phone":"04121234567"}}')}
        with self.assertRaises(HttpError) as raised:
            _checkout(event, repository, claims)
        self.assertEqual(raised.exception.code, "exchange_rate_unavailable")
        repository.checkout.assert_not_called()

    @patch("ecommerce_api.handler._verified_profile")
    def test_checkout_remembers_validated_payer_after_order(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        repository.published_exchange_rate.return_value = {"rate": 916.6477, "source": "bcv.today", "effectiveDate": datetime.now(timezone.utc).date().isoformat()}
        event = {"headers": {"Idempotency-Key": "checkout-payer"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{"product_id":"p","quantity":1}],'
            '"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},"delivery_method":"realtime",'
            '"delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"mobile",'
            '"payment_reference":"12345678","payer":{"bankCode":"0102","document":"V12345678","phone":"04121234567"}}')}
        self.assertEqual(_checkout(event, repository, claims), (201, {"id": "order-1"}))
        repository.save_payment_method.assert_called_once_with(
            claims, "shop.example.invalid", "mobile",
            {"bankCode": "0102", "document": "V12345678", "phone": "04121234567", "holder": None})

    def test_checkout_rejects_invalid_payer_before_creating_order(self):
        repository = Mock()
        event = {"headers": {"Idempotency-Key": "checkout-payer"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{}],"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},'
            '"delivery_method":"realtime","payment_method":"mobile","payment_reference":"12345678",'
            '"payer":{"bankCode":"0102","document":"V12345678"}}')}
        with self.assertRaises(HttpError):
            _checkout(event, repository, {})
        repository.checkout.assert_not_called()

    @patch("ecommerce_api.handler._verified_profile")
    def test_cash_checkout_ignores_payer(self, verify):
        verify.return_value = {"iss": "issuer", "sub": "subject"}
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        event = {"headers": {"Idempotency-Key": "checkout-cash"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{}],"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},'
            '"delivery_method":"realtime","delivery_method_id":"00000000-0000-0000-0000-000000000020","payment_method":"cash","payer":{"bankCode":"x"}}')}
        self.assertEqual(_checkout(event, repository, {})[0], 201)
        repository.save_payment_method.assert_not_called()

    @patch("ecommerce_api.handler._verified_profile")
    def test_customer_payment_methods_are_scoped_to_identity_and_domain(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.payment_methods.return_value = []
        event = {"requestContext": {"http": {"method": "GET"}},
                 "queryStringParameters": {"domain": "shop.example.invalid"}}
        self.assertEqual(_customer_portal(event, repository, claims, "/v1/storefront/me/payment-methods"),
                         (200, {"items": []}))
        repository.payment_methods.assert_called_once_with(claims, "shop.example.invalid")

    def test_payment_configuration_validates_pos_and_custom_methods(self):
        valid = {"configuration": {"payments": {"punto-venta-entrega": True, "punto-venta-retiro": False},
                 "paymentDetails": {"customMethods": [
                     {"id": "zelle", "name": "Zelle", "instructions": "Envía a pagos@example.invalid", "enabled": True}]}}}
        self.assertIsNone(_validate_payment_configuration(valid))
        for methods in ([{"id": "Zelle!", "name": "Zelle", "instructions": "x", "enabled": True}],
                        [{"id": "a", "name": "A", "instructions": "x", "enabled": True}],
                        [{"id": "a", "name": "Aa", "instructions": "x", "enabled": True},
                         {"id": "a", "name": "Bb", "instructions": "y", "enabled": True}],
                        [{"id": "a", "name": "Aa", "instructions": "x", "enabled": "yes"}]):
            with self.assertRaises(HttpError):
                _validate_payment_configuration({"configuration": {"paymentDetails": {"customMethods": methods}}})
        with self.assertRaises(HttpError):
            _validate_payment_configuration({"configuration": {"payments": {"punto-venta-entrega": "true"}}})

    @patch("ecommerce_api.handler._verified_profile")
    def test_checkout_forwards_pos_and_custom_methods(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.checkout.return_value = {"id": "order-1"}
        base = ('{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{"product_id":"p","quantity":1}],'
                '"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},"delivery_method":"realtime",'
                '"delivery_method_id":"00000000-0000-0000-0000-000000000020",')
        pos = {"headers": {"Idempotency-Key": "checkout-pos"}, "body": base + '"payment_method":"pos"}'}
        self.assertEqual(_checkout(pos, repository, claims)[0], 201)
        stripe = {"headers": {"Idempotency-Key": "checkout-stripe"}, "body": base + '"payment_method":"stripe"}'}
        self.assertEqual(_checkout(stripe, repository, claims)[0], 201)
        self.assertEqual(repository.checkout.call_args.args[1]["payment_method"], "stripe")
        custom = {"headers": {"Idempotency-Key": "checkout-custom"}, "body": base + (
            '"payment_method":"custom","payment_method_id":"zelle","payment_reference":"778899",'
            '"payer":{"bankCode":"0102","document":"V12345678"}}')}
        self.assertEqual(_checkout(custom, repository, claims)[0], 201)
        repository.save_payment_method.assert_not_called()
        for body in ('"payment_method":"custom","payment_reference":"778899"}',
                     '"payment_method":"custom","payment_method_id":"zelle"}'):
            with self.assertRaises(HttpError):
                _checkout({"headers": {"Idempotency-Key": "bad"}, "body": base + body}, repository, claims)

    def test_custom_checkout_sends_method_id_to_database(self):
        from ecommerce_api.repository import EcommerceRepository
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {"id": "order-1"}}
        EcommerceRepository(connection).checkout({"iss": "issuer", "sub": "subject"}, {
            "domain": "shop", "node_id": self.NODE_ID, "items": [], "delivery": {}, "delivery_method": "realtime",
            "delivery_method_id": "00000000-0000-0000-0000-000000000020",
            "delivery_method_id": "00000000-0000-0000-0000-000000000020",
            "payment_method": "custom", "payment_method_id": "zelle", "payment_reference": "778899"}, "key")
        self.assertEqual(connection.execute.call_args.args[1][6],
                         {"method": "custom", "reference": "778899", "methodId": "zelle"})

    def test_checkout_uses_canonical_delivery_database_command(self):
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {"id": "order-1", "total": "12.00"}}
        EcommerceRepository(connection).checkout({"iss": "issuer", "sub": "subject"}, {
            "domain": "shop", "node_id": self.NODE_ID, "items": [], "delivery": {},
            "delivery_method": "pickup", "delivery_method_id": "00000000-0000-0000-0000-000000000020",
            "payment_method": "cash"}, "key")
        self.assertIn("checkout_metodo_entrega_crear", connection.execute.call_args.args[0])

    def test_bank_checkout_persists_exchange_evidence_for_finance(self):
        from ecommerce_api.repository import EcommerceRepository
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {"id": "order-1", "total": "112.00"}}
        EcommerceRepository(connection).checkout({"iss": "issuer", "sub": "subject"}, {
            "domain": "shop", "node_id": self.NODE_ID, "items": [], "delivery": {}, "delivery_method": "realtime",
            "delivery_method_id": "00000000-0000-0000-0000-000000000020",
            "payment_method": "mobile", "payment_reference": "54646546",
            "_payer": {"bankCode": "0102", "document": "V12345678", "phone": "04121234567"},
            "_exchange_rate": {"rate": "914.0218", "source": "BCV", "effectiveDate": "2026-11-16"},
        }, "key")
        declaration = connection.execute.call_args_list[1].args[1][1]
        self.assertEqual(
            connection.execute.call_args_list[1].args[0],
            "SELECT ventas_digitales.pago_declaracion_registrar(%s::uuid,%s::jsonb)",
        )
        self.assertEqual(declaration["exchangeRate"], "914.0218")
        self.assertEqual(declaration["exchangeRateEffectiveDate"], "2026-11-16")
        self.assertEqual(declaration["exchangeRateSource"], "BCV")
        self.assertEqual(declaration["amountVES"], "102370.44")

    def test_checkout_rejects_bank_payment_without_reference(self):
        event = {"headers": {"Idempotency-Key": "checkout-mobile"}, "body": (
            '{"domain":"shop.example.invalid","node_id":"00000000-0000-0000-0000-000000000010","items":[{}],"delivery":{"address":"QA Street","latitude":10.48,"longitude":-66.9},'
            '"delivery_method":"realtime","payment_method":"mobile"}')}
        with self.assertRaises(HttpError):
            _checkout(event, Mock(), {})

    @patch("ecommerce_api.handler._verified_profile")
    def test_customer_orders_are_derived_from_identity_and_domain(self, verify):
        claims = {"iss": "issuer", "sub": "subject"}
        verify.return_value = claims
        repository = Mock()
        repository.customer_read.return_value = []
        event = {"requestContext": {"http": {"method": "GET"}},
                 "queryStringParameters": {"domain": "shop.example.invalid"}}
        self.assertEqual(_customer_portal(event, repository, claims, "/v1/storefront/orders"),
                         (200, {"items": []}))
        repository.customer_read.assert_called_once_with(
            claims, "shop.example.invalid", "orders", limit=25)

    @patch("ecommerce_api.handler._verified_profile")
    def test_customer_payment_report_uses_verified_identity_and_global_text(self, verify):
        verify.return_value = {"iss": "issuer", "sub": "subject"}
        repository = Mock()
        repository.report_customer_payment.return_value = {"status": "PENDING"}
        event = {"requestContext": {"http": {"method": "PATCH"}},
                 "headers": {"Idempotency-Key": "report-1"},
                 "queryStringParameters": {"domain": "shop.example.invalid"},
                 "body": '{"version":2,"reference":" PT-ABC-01 ","bank":" Banco Portugal "}'}
        path = "/v1/storefront/orders/00000000-0000-0000-0000-000000000001"
        self.assertEqual(_customer_portal(event, repository, {}, path), (200, {"status": "PENDING"}))
        args = repository.report_customer_payment.call_args.args
        self.assertEqual(args[0], verify.return_value)
        self.assertEqual(args[3:], (2, "PT-ABC-01", "Banco Portugal", "report-1"))
        for body in ['{"version":true,"reference":"ABC"}', '{"version":2,"reference":"ABC","status":"PAID"}',
                     '{"version":2,"reference":""}', '{"version":2,"reference":"ABC","bank":23}']:
            event["body"] = body
            with self.assertRaises(HttpError):
                _customer_portal(event, repository, {}, path)

    def test_address_coordinates_are_cast_to_numeric(self):
        from ecommerce_api.repository import EcommerceRepository
        connection = Mock()
        connection.execute.return_value.fetchone.return_value = {"value": {"id": "a", "version": 1}}
        EcommerceRepository(connection).save_address(
            {"iss": "issuer", "sub": "subject"}, "shop.example.invalid",
            {"label": "Casa", "address": "Calle 1", "zone": "Centro", "latitude": 10.48, "longitude": -66.9})
        self.assertIn("%s::numeric,%s::numeric", connection.execute.call_args.args[0])

    @patch("ecommerce_api.handler._verified_profile")
    def test_customer_portal_requires_store_domain(self, verify):
        verify.return_value = {"iss": "issuer", "sub": "subject"}
        with self.assertRaises(HttpError):
            _customer_portal({"requestContext": {"http": {"method": "GET"}}}, Mock(), {},
                             "/v1/storefront/me")

    @patch("ecommerce_api.handler._verified_profile")
    def test_phone_reference_is_requested_separately_from_private_profile(self, verify):
        verify.return_value = {"iss":"issuer", "sub":"subject"}
        repository = Mock()
        repository.customer_read.return_value = {"id":"customer", "phone":"+351912345678"}
        repository.phone_countries.return_value = {"version":"test-v1", "items":[{"country":"PT","callingCode":"351"}]}
        event = {"requestContext":{"http":{"method":"GET"}}, "queryStringParameters":{"domain":"shop.example.invalid"}}
        status, profile = _customer_portal(event, repository, {}, '/v1/storefront/me')
        self.assertEqual((status, profile['phoneCountry']), (200, 'PT'))
        self.assertNotIn('phoneCountries', profile)
        repository.phone_countries.assert_not_called()
        event['queryStringParameters']['phone_countries'] = '1'
        _, profile = _customer_portal(event, repository, {}, '/v1/storefront/me')
        self.assertEqual(profile['phoneCountries']['items'][0]['callingCode'], '351')
        repository.phone_countries.assert_called_once_with()

    @patch.dict("os.environ", {"COGNITO_ISSUER": "https://issuer.invalid", "STOREFRONT_COGNITO_CLIENT_ID": "store-client"})
    def test_profile_requires_storefront_id_token_claims(self):
        valid = {"iss": "https://issuer.invalid", "sub": "customer", "aud": "store-client",
                 "token_use": "id", "email": "customer@example.invalid", "email_verified": "true"}
        self.assertEqual(_verified_profile(valid), valid)
        for field, value in (("aud", "admin-client"), ("token_use", "access"), ("email_verified", "false")):
            rejected = {**valid, field: value}
            with self.assertRaises(HttpError):
                _verified_profile(rejected)

    @patch("ecommerce_api.handler._verified_profile")
    def test_international_transfer_creates_pending_order_without_payer_or_bcv(self, verify):
        import json
        verify.return_value={'iss':'issuer','sub':'subject'}
        repository=Mock();repository.payment_configuration.return_value={'paymentDetails':{'bankTransfer':{'schemaVersion':2}}}
        repository.checkout.return_value={'id':'order','status':'PENDING'}
        payload={'domain':'shop.example.invalid','node_id':self.NODE_ID,'items':[{'product_id':'product','quantity':1}],
                 'delivery':{},'delivery_method':'pickup','delivery_method_id':'00000000-0000-0000-0000-000000000020','payment_method':'transfer'}
        event={'headers':{'Idempotency-Key':'international-transfer'},'body':json.dumps(payload)}
        self.assertEqual(_checkout(event,repository,verify.return_value)[0],201)
        sent=repository.checkout.call_args.args[1]
        self.assertTrue(sent['_generic_transfer']);self.assertIsNone(sent['_payer']);self.assertIsNone(sent['_exchange_rate'])
        repository.published_exchange_rate.assert_not_called();repository.save_payment_method.assert_not_called()

    @patch("ecommerce_api.handler._verified_profile")
    def test_client_cannot_enable_international_transfer_for_a_legacy_store(self, verify):
        import json
        verify.return_value={'iss':'issuer','sub':'subject'}
        repository=Mock();repository.payment_configuration.return_value={'paymentDetails':{'bankTransfer':None}}
        payload={'domain':'shop.example.invalid','node_id':self.NODE_ID,'items':[{'product_id':'product','quantity':1}],
                 'delivery':{},'delivery_method':'pickup','delivery_method_id':'00000000-0000-0000-0000-000000000020','payment_method':'transfer','_generic_transfer':True}
        with self.assertRaises(HttpError):
            _checkout({'headers':{'Idempotency-Key':'forged-format'},'body':json.dumps(payload)},repository,verify.return_value)
        repository.checkout.assert_not_called()
