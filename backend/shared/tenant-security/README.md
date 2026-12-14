Identidad, permisos y aislamiento por tenant.


## Idioma del contexto frontend

Después de que `current_frontend_context()` compruebe pertenencia al espacio,
`identity_access.frontend_context` proyecta `tenants.default_locale` y
`users.preferred_locale`. La consulta queda limitada al tenant seleccionado y al
actor resuelto por identidad; no usa parámetros de navegador como identidad ni
cambia permisos. No requiere nuevos grants ni modifica preferencias.

Prueba local pendiente: `test_identity_locale.py` (solo dobles; sin AWS/SQL).
La Lambda de descubrimiento de espacios debe publicarse para que entregue estos
campos; desplegar solo la imagen API de Uonify no publica esa Lambda.
