# Referencia compartida de teléfonos

`phone-countries.mjs` contiene los 245 países/regiones geográficos de
python-phonenumbers 9.0.45. Es una única referencia frontend para todos los
storefronts, independiente de tenant, dominio, sesión, API y base de datos.
Mantiene indicativos compartidos (por ejemplo US/CA +1); no son duplicados.
La versión cambia al actualizar datos desde la fuente indicada en el fichero.
El bundle versionado por el build sustituye la caché local de países.

No contiene datos personales ni valida números. El backend conserva
`phonenumbers`, validación por región y persistencia E.164. Etiquetas españolas
y portuguesas proceden de la referencia anterior, sin ampliar el sistema de
traducción de interfaz ni resolver su integración pendiente con Ecommerce.

La migración Database 190 permanece inmutable por estar publicada. El cliente
nuevo no consulta su tabla; la ruta antigua se conserva para compatibilidad.
Pruebas de integridad: `storefront/src/phone-countries.test.mjs`, dentro de la
suite Node existente. No se han ejecutado tras este cambio.
