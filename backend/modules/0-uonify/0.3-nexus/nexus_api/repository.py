import json
from datetime import datetime


class NexusRepository:
    def __init__(self, connection):
        self.connection = connection

    def start(self, company_id, provider, mode, state_hash, expires_at, key):
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_iniciar(%s,%s,%s,%s,%s,%s) value",
            (company_id, provider, mode, state_hash, expires_at, key)).fetchone()['value']

    def company(self, company_id):
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_empresa(%s) value", (company_id,)).fetchone()['value']

    def current_connection(self, company_id, provider):
        return self.connection.execute(
            "SELECT integraciones.proveedor_conexion_actual(%s,%s) value",
            (company_id, provider)).fetchone()['value']

    def resume(self, company_id, provider, state_hash, expires_at, key):
        return self.connection.execute(
            "SELECT integraciones.proveedor_conexion_reanudar(%s,%s,%s,%s,%s) value",
            (company_id, provider, state_hash, expires_at, key)).fetchone()['value']

    def disconnect_context(self, company_id, provider):
        return self.connection.execute(
            "SELECT integraciones.proveedor_conexion_desconexion_contexto(%s,%s) value",
            (company_id, provider)).fetchone()['value']

    def disconnect(self, company_id, provider, version, key):
        return self.connection.execute(
            "SELECT integraciones.proveedor_conexion_desconectar(%s,%s,%s,%s) value",
            (company_id, provider, version, key)).fetchone()['value']

    def mark_action(self, company_id, attempt_id, version, account_ref):
        self.connection.execute("SELECT set_config('app.current_operation','integrations.provider_onboarding.action',true)")
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_accion(%s,%s,%s,%s) value",
            (company_id, attempt_id, version, account_ref)).fetchone()['value']

    def resolve(self, company_id, state_hash):
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_resolver(%s,%s) value",
            (company_id, state_hash)).fetchone()['value']

    def complete(self, company_id, state_hash, status):
        value = self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_completar(%s,%s,%s,%s,%s,%s,%s) value",
            (company_id, state_hash, status['account_ref'], status['charges_enabled'],
             status['payouts_enabled'], status['details_submitted'],
             status['requirements_due_count'])).fetchone()['value']
        self._payment_methods(status)
        return value

    def webhook(self, account_ref, event_id, event_type, created_at, status):
        value = self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_evento(%s,%s,%s,%s,%s,%s,%s,%s) value",
            (account_ref, event_id, event_type, created_at, status['charges_enabled'],
             status['payouts_enabled'], status['details_submitted'],
             status['requirements_due_count'])).fetchone()['value']
        self._payment_methods(status)
        return value

    def _payment_methods(self, status):
        methods = status.get('payment_methods')
        if methods is not None:
            self.connection.execute(
                "SELECT integraciones.proveedor_metodos_actualizar(%s,%s::jsonb)",
                (status['account_ref'], json.dumps(methods)))

    def checkout_start(self, issuer, subject, domain, order_id, key):
        payment = self.connection.execute(
            "SELECT integraciones.stripe_checkout_iniciar(%s,%s,%s,%s,%s) value",
            (issuer, subject, domain, order_id, key)).fetchone()['value']
        payment['payment_methods'] = self.connection.execute(
            "SELECT integraciones.stripe_metodos_tienda(%s) value", (domain,)).fetchone()['value']
        return payment

    def checkout_attach(self, attempt_id, session_id):
        return self.connection.execute(
            "SELECT integraciones.stripe_checkout_sesion_adjuntar(%s,%s) value",
            (attempt_id, session_id)).fetchone()['value']

    def checkout_webhook(self, values):
        return self.connection.execute(
            "SELECT integraciones.stripe_checkout_evento(%s,%s,%s,%s,%s,%s,%s,%s) value",
            (values['account_ref'], values['session_id'], values['event_id'], values['event_type'],
             datetime.fromisoformat(values['created_at']), values['payment_status'],
             values['amount_total'], values['currency'])).fetchone()['value']

    def checkout_status(self, issuer, subject, order_id):
        return self.connection.execute(
            "SELECT integraciones.stripe_checkout_estado(%s,%s,%s) value",
            (issuer, subject, order_id)).fetchone()['value']
