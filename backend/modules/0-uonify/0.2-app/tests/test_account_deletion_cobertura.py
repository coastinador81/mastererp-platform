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
3) ninguna tabla con un guardia que rechaza todo DELETE queda al alcance de la baja, salvo la deuda
   conocida, que se anota aquí y se quita al arreglarla.
No comprueban el orden de las FK NO ACTION entre tablas que sí caen: está en el ROADMAP.
"""
import re
from app.account_deletion_data import PRIVATE_TABLES

FUERA = float('inf')
ESQUEMA = '(SELECT oid FROM pg_namespace WHERE nspname=current_schema())'
# Deuda conocida (07-12-2026): el guardia inmutable de creative_candidate_inspections (migración
# 100) no tiene excepción de baja, así que la baja de una cuenta con inspecciones aborta. Se quita
# de aquí en la migración que lo arregle; la prueba falla si sigue anotada una vez arreglada.
INMUTABLES_CONOCIDAS = {'creative_candidate_inspections'}


def catalogo(c):
    tablas = {row['relname'] for row in c.execute(f'''SELECT c.relname FROM pg_class c
        JOIN pg_attribute a ON a.attrelid=c.oid AND a.attname='user_id' AND NOT a.attisdropped
        WHERE c.relnamespace={ESQUEMA} AND c.relkind IN ('r','p')''').fetchall()}
    fks = c.execute(f'''SELECT h.relname hija, p.relname padre, k.confdeltype accion,
        bool_and(a.attnotnull) obligatoria
        FROM pg_constraint k JOIN pg_class h ON h.oid=k.conrelid JOIN pg_class p ON p.oid=k.confrelid
        JOIN pg_attribute a ON a.attrelid=k.conrelid AND a.attnum=ANY(k.conkey)
        WHERE k.contype='f' AND h.relnamespace={ESQUEMA}
        GROUP BY k.oid,h.relname,p.relname,k.confdeltype''').fetchall()
    # Disparadores BEFORE DELETE por fila (tgtype: 1 fila, 2 BEFORE, 8 DELETE).
    guardias = c.execute(f'''SELECT c.relname tabla, f.prosrc fuente FROM pg_trigger t
        JOIN pg_class c ON c.oid=t.tgrelid JOIN pg_proc f ON f.oid=t.tgfoid
        WHERE NOT t.tgisinternal AND c.relnamespace={ESQUEMA}
          AND (t.tgtype::int & 1)<>0 AND (t.tgtype::int & 2)<>0 AND (t.tgtype::int & 8)<>0''').fetchall()
    return tablas, fks, guardias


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


def test_toda_tabla_con_user_id_cae_en_la_baja(environment):
    config, google, db = environment
    with db.connect() as c:
        tablas, fks, _ = catalogo(c)
    assert len(tablas) > 100 and set(PRIVATE_TABLES) <= tablas
    paso = pasos(fks, solo_obligatorias=True)
    assert sorted(t for t in tablas - {'account_deletions'} if paso.get(t, FUERA) == FUERA) == []
    # account_deletions conserva su fila sin dueño: es el registro de la propia baja.
    assert 'account_deletions' not in PRIVATE_TABLES
    assert [fk['accion'] for fk in fks if fk['hija'] == 'account_deletions' and fk['padre'] == 'users'] == ['n']


def test_los_guardias_de_baja_caen_antes_que_users_y_ninguna_inmutable_queda_al_alcance(environment):
    config, google, db = environment
    with db.connect() as c:
        tablas, fks, guardias = catalogo(c)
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
    assert {t for t in inmutables if pronto.get(t, FUERA) <= ultima} == INMUTABLES_CONOCIDAS
