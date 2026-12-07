# 2.10.6 Métodos de entrega

Pantalla administrativa para configurar retiro, reparto propio y transportistas externos
por empresa y nodo. Consume exclusivamente el API canónico de Transporte.

El listado operativo oculta archivados y ofrece una vista accesible `Archivados`.
Los roles con `transport.delivery_methods.write` pueden desarchivar un método;
vuelve inactivo y sin publicaciones, para revisar nodos, cobertura y tarifas antes
de una activación posterior. Los roles de lectura conservan la consulta histórica.
