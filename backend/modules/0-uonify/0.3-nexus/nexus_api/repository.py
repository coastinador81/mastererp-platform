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
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_completar(%s,%s,%s,%s,%s,%s,%s) value",
            (company_id, state_hash, status['account_ref'], status['charges_enabled'],
             status['payouts_enabled'], status['details_submitted'],
             status['requirements_due_count'])).fetchone()['value']

    def webhook(self, account_ref, event_id, event_type, created_at, status):
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_evento(%s,%s,%s,%s,%s,%s,%s,%s) value",
            (account_ref, event_id, event_type, created_at, status['charges_enabled'],
             status['payouts_enabled'], status['details_submitted'],
             status['requirements_due_count'])).fetchone()['value']
