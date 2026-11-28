-- SUPERSEDED by mastererp-database schema/135_unify_purchase_order_status.sql.
-- Do not apply: 135 migrates this table into administracion.estados_orden_compra, renames it to
-- operaciones.orden_compra_recepcion_estado_legacy and replaces the functions below with wrappers.
-- Kept only as a record of what was applied to DEV before the unification.
DO $$ BEGIN
 IF to_regprocedure('administracion.purchase_order_status_change(uuid,uuid,text,bigint,text)') IS NOT NULL THEN
  RAISE EXCEPTION '001_receipt_order_status.sql is superseded by database migration 135';
 END IF;
END $$;

CREATE TABLE IF NOT EXISTS operaciones.orden_compra_recepcion_estado (
    company_id uuid NOT NULL,
    purchase_order_id uuid NOT NULL,
    status text NOT NULL CHECK (status IN ('aprobado', 'enviado', 'transito', 'recepcion', 'recibida', 'completado')),
    version bigint NOT NULL CHECK (version > 0),
    updated_by uuid NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (company_id, purchase_order_id)
);

REVOKE ALL ON operaciones.orden_compra_recepcion_estado FROM PUBLIC;

CREATE OR REPLACE FUNCTION operaciones.recepcion_orden_estado_leer(
    p_company_id uuid,
    p_purchase_order_id uuid,
    p_finance_status text
) RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, operaciones
AS $$
DECLARE
    v_status text;
    v_version bigint;
BEGIN
    SELECT status, version INTO v_status, v_version
      FROM operaciones.orden_compra_recepcion_estado
     WHERE company_id = p_company_id AND purchase_order_id = p_purchase_order_id;

    IF NOT FOUND THEN
        v_status := CASE lower(coalesce(p_finance_status, ''))
            WHEN 'aprobado' THEN 'aprobado'
            WHEN 'aprobada' THEN 'aprobado'
            WHEN 'approved' THEN 'aprobado'
            WHEN 'enviada' THEN 'enviado'
            WHEN 'enviado' THEN 'enviado'
            WHEN 'sent' THEN 'enviado'
            WHEN 'issued' THEN 'enviado'
            WHEN 'en tránsito' THEN 'transito'
            WHEN 'tránsito' THEN 'transito'
            WHEN 'recepción' THEN 'recepcion'
            ELSE lower(coalesce(p_finance_status, ''))
        END;
        v_version := 0;
    END IF;

    RETURN jsonb_build_object('status', v_status, 'version', v_version);
END;
$$;

CREATE OR REPLACE FUNCTION operaciones.recepcion_orden_estado_actualizar(
    p_company_id uuid,
    p_purchase_order_id uuid,
    p_current_status text,
    p_status text,
    p_expected_version bigint
) RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, operaciones
AS $$
DECLARE
    v_actor uuid;
    v_status text;
    v_version bigint;
    v_operation text := current_setting('app.current_operation', true);
BEGIN
    IF v_operation IS DISTINCT FROM 'operations.inventory.receipts.update'
       OR nullif(current_setting('app.current_user_id', true), '') IS NULL
       OR nullif(current_setting('app.current_tenant_id', true), '') IS NULL THEN
        RAISE EXCEPTION USING ERRCODE = '42501', MESSAGE = 'Receipt update is not authorized';
    END IF;

    v_actor := current_setting('app.current_user_id', true)::uuid;

    IF p_status NOT IN ('aprobado', 'enviado', 'transito', 'recepcion', 'recibida', 'completado') THEN
        RAISE EXCEPTION USING ERRCODE = '22023', MESSAGE = 'Invalid receipt status';
    END IF;

    IF NOT (
        (p_current_status = 'aprobado' AND p_status = 'enviado') OR
        (p_current_status = 'enviado' AND p_status = 'transito') OR
        (p_current_status = 'transito' AND p_status = 'recepcion') OR
        (p_current_status = 'recepcion' AND p_status = 'recibida') OR
        (p_current_status = 'recibida' AND p_status = 'completado') OR
        (p_current_status IN ('aprobado', 'enviado', 'transito', 'recepcion') AND p_status = 'completado')
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '23514', MESSAGE = 'Invalid receipt status transition';
    END IF;

    IF p_expected_version <> 0 AND NOT EXISTS (
        SELECT 1 FROM operaciones.orden_compra_recepcion_estado
         WHERE company_id = p_company_id AND purchase_order_id = p_purchase_order_id
    ) THEN
        RAISE EXCEPTION USING ERRCODE = '40001', MESSAGE = 'Receipt status version is stale';
    END IF;

    INSERT INTO operaciones.orden_compra_recepcion_estado
        (company_id, purchase_order_id, status, version, updated_by, updated_at)
    VALUES (p_company_id, p_purchase_order_id, p_status, 1, v_actor, now())
    ON CONFLICT (company_id, purchase_order_id) DO UPDATE
       SET status = EXCLUDED.status,
           version = operaciones.orden_compra_recepcion_estado.version + 1,
           updated_by = EXCLUDED.updated_by,
           updated_at = now()
     WHERE operaciones.orden_compra_recepcion_estado.version = p_expected_version
       AND operaciones.orden_compra_recepcion_estado.status = p_current_status
    RETURNING status, version INTO v_status, v_version;

    IF NOT FOUND THEN
        RAISE EXCEPTION USING ERRCODE = '40001', MESSAGE = 'Receipt status was updated by another user';
    END IF;

    RETURN jsonb_build_object('status', v_status, 'version', v_version);
END;
$$;

REVOKE ALL ON FUNCTION operaciones.recepcion_orden_estado_leer(uuid, uuid, text) FROM PUBLIC;
REVOKE ALL ON FUNCTION operaciones.recepcion_orden_estado_actualizar(uuid, uuid, text, text, bigint) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION operaciones.recepcion_orden_estado_leer(uuid, uuid, text) TO mastererp_app;
GRANT EXECUTE ON FUNCTION operaciones.recepcion_orden_estado_actualizar(uuid, uuid, text, text, bigint) TO mastererp_app;
