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

    def mark_action(self, company_id, attempt_id, version, account_ref):
        self.connection.execute("SELECT set_config('app.current_operation','integrations.provider_onboarding.action',true)")
        return self.connection.execute(
            "SELECT integraciones.proveedor_onboarding_accion(%s,%s,%s,%s) value",
            (company_id, attempt_id, version, account_ref)).fetchone()['value']
