"""Qué borra la baja de cuenta, comprobado contra el catálogo real del esquema de la prueba.

Encargo del CEO del 07-12-2026 sobre la radiografía REA-BORRADO-CUENTA-COBERTURA-20261207: ya no
se exige que PRIVATE_TABLES sea igual al conjunto de tablas con user_id, sino el invariante.
La baja borra PRIVATE_TABLES una a una, en su orden, y al final la fila de users; lo demás cae por
ON DELETE CASCADE. Estas pruebas leen pg_constraint, pg_attribute y pg_trigger (con todas las
migraciones aplicadas) y exigen:
1) toda tabla con user_id está en PRIVATE_TABLES o tiene un camino de FK en cascada hasta users o
   hasta una de ellas. Solo cuentan las FK con todas sus columnas NOT NULL: si una es NULL, la fila
   no cae por esa FK. La excepción es account_deletions, el registro de la baja (SET NULL).
2) las tablas cuyo guardia solo deja borrar durante la baja y con la fila de users presente
   (uonify.deleting_user y deletion_requested_at) caen antes del DELETE de users.
3) ninguna tabla con un guardia que rechaza todo DELETE queda al alcance de la baja (la 153 dio a
   creative_candidate_inspections su excepción de baja).
4) ninguna FK NO ACTION o RESTRICT frena la baja: la fila hija cae en una sentencia anterior a la
   de su padre o, en la misma, a un nivel de cascada no mayor, porque PostgreSQL dispara las
   acciones RI por niveles. Lo garantizan la 152 y el orden de PRIVATE_TABLES, que borra antes
   las hijas cuyas FK no pasan a cascada para no cambiar «Borrar conversación».
"""
import re
from app.account_deletion_data import PRIVATE_TABLES

FUERA = float('inf')
ESQUEMA = '(SELECT oid FROM pg_namespace WHERE nspname=current_schema())'
# purge() borra billing_reminders antes que PRIVATE_TABLES, por su suscripción: no tiene user_id.
BORRADAS_ANTES = {'billing_reminders'}


def catalogo(c):
    tablas = {row['relname'] for row in c.execute(f'''SELECT c.relname FROM pg_class c
        JOIN pg_attribute a ON a.attrelid=c.oid AND a.attname='user_id' AND NOT a.attisdropped
        WHERE c.relnamespace={ESQUEMA} AND c.relkind IN ('r','p')''').fetchall()}
    fks = c.execute(f'''SELECT k.conname nombre, h.relname hija, p.relname padre,
        k.confdeltype accion, bool_and(a.attnotnull) obligatoria
        FROM pg_constraint k JOIN pg_class h ON h.oid=k.conrelid JOIN pg_class p ON p.oid=k.confrelid
        JOIN pg_attribute a ON a.attrelid=k.conrelid AND a.attnum=ANY(k.conkey)
        WHERE k.contype='f' AND h.relnamespace={ESQUEMA}
        GROUP BY k.oid,k.conname,h.relname,p.relname,k.confdeltype''').fetchall()
    # Disparadores BEFORE DELETE por fila (tgtype: 1 fila, 2 BEFORE, 8 DELETE).
    guardias = c.execute(f'''SELECT c.relname tabla, f.prosrc fuente FROM pg_trigger t
        JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_proc f ON f.oid=t.tgfoid
        WHERE NOT t.tgisinternal AND c.relnamespace={ESQUEMA}
          AND (t.tgtype::int & 1)<>0 AND (t.tgtype::int & 2)<>0 AND (t.tgtype::int & 8)<>0''').fetchall()
    return tablas, fks, guardias


def catalogo_migrado(db):
    """El fixture environment solo crea el esquema vacío: se migra antes de leer el catálogo, con la
    misma función que create_app lanza al arrancar."""
    db.migrate()
    with db.connect() as c:
        return catalogo(c)


def pasos(fks, solo_obligatorias):
    """Sentencia de la baja en la que cae cada tabla: su índice en PRIVATE_TABLES o el del primer
    antecesor del que cae en cascada; users es la última. Lo que no aparece no cae nunca."""
    paso = {}
    for indice, tabla in enumerate(PRIVATE_TABLES):
        paso.setdefault(tabla, indice)
    paso['users'] = len(PRIVATE_TABLES)
    cambia = True
    while cambia:
        cambia = False
        for fk in fks:
            if fk['accion'] != 'c' or (solo_obligatorias and not fk['obligatoria']):
                continue
            if paso.get(fk['padre'], FUERA) < paso.get(fk['hija'], FUERA):
                paso[fk['hija']] = paso[fk['padre']]
                cambia = True
    return paso


def niveles(fks, paso, solo_obligatorias):
    """Nivel de cascada de cada tabla dentro de su sentencia: 0 la que se borra explícitamente
    (y users), y uno más por cada FK en cascada desde una tabla que cae en la misma sentencia."""
    nivel = {'users': 0}
    for indice, tabla in enumerate(PRIVATE_TABLES):
        if paso[tabla] == indice:
            nivel.setdefault(tabla, 0)
    cambia = True
    while cambia:
        cambia = False
        for fk in fks:
            if fk['accion'] != 'c' or (solo_obligatorias and not fk['obligatoria']):
                continue
            hija, padre = fk['hija'], fk['padre']
            if padre not in nivel or paso.get(hija) != paso[padre]:
                continue
            if nivel[padre] + 1 < nivel.get(hija, FUERA):
                nivel[hija] = nivel[padre] + 1
                cambia = True
    return nivel


def test_toda_tabla_con_user_id_cae_en_la_baja(environment):
    config, google, db = environment
    tablas, fks, _ = catalogo_migrado(db)
    assert len(tablas) > 100 and set(PRIVATE_TABLES) <= tablas
    paso = pasos(fks, solo_obligatorias=True)
    assert sorted(t for t in tablas - {'account_deletions'} if paso.get(t, FUERA) == FUERA) == []
    # account_deletions conserva su fila sin dueño: es el registro de la propia baja.
    assert 'account_deletions' not in PRIVATE_TABLES
    assert [fk['accion'] for fk in fks if fk['hija'] == 'account_deletions' and fk['padre'] == 'users'] == ['n']


def test_los_guardias_de_baja_caen_antes_que_users_y_ninguna_inmutable_queda_al_alcance(environment):
    config, google, db = environment
    tablas, fks, guardias = catalogo_migrado(db)
    con_users, inmutables = set(), set()
    for guardia in guardias:
        if 'uonify.deleting_user' not in guardia['fuente']:
            inmutables.add(guardia['tabla'])
        elif re.search(r'\bFROM\s+users\b', guardia['fuente']):
            con_users.add(guardia['tabla'])
    assert len(con_users) >= 20 and len(inmutables) >= 5
    ultima = len(PRIVATE_TABLES)
    tarde, pronto = pasos(fks, solo_obligatorias=True), pasos(fks, solo_obligatorias=False)
    # En la cascada de users la fila de users ya no está y el guardia rechazaría el DELETE.
    assert sorted(t for t in con_users if tarde.get(t, FUERA) >= ultima) == []
    assert sorted(t for t in inmutables if pronto.get(t, FUERA) <= ultima) == []


def test_ninguna_fk_sin_cascada_frena_la_baja(environment):
    config, google, db = environment
    _, fks, _ = catalogo_migrado(db)
    # Cordura: con el esquema sin migrar no habría FK y la prueba pasaría en vacío.
    assert len(fks) > 200
    ultima = len(PRIVATE_TABLES)
    # Peor caso: la fila hija cae lo más tarde posible y la fila padre lo más pronto posible.
    tarde, pronto = pasos(fks, solo_obligatorias=True), pasos(fks, solo_obligatorias=False)
    nivel_tarde, nivel_pronto = niveles(fks, tarde, True), niveles(fks, pronto, False)
    frenan = []
    for fk in fks:
        hija, padre = fk['hija'], fk['padre']
        if fk['accion'] not in ('a', 'r') or pronto.get(padre, FUERA) > ultima:
            continue
        # Un DELETE de una tabla de PRIVATE_TABLES se lleva todas sus filas a la vez.
        if hija in BORRADAS_ANTES or (hija == padre and hija in PRIVATE_TABLES):
            continue
        if tarde.get(hija, FUERA) < pronto[padre]:
            continue
        if tarde.get(hija) == pronto[padre] and \
                nivel_tarde.get(hija, FUERA) <= nivel_pronto.get(padre, FUERA):
            continue
        frenan.append(f"{hija}.{fk['nombre']} -> {padre}")
    assert sorted(frenan) == []
