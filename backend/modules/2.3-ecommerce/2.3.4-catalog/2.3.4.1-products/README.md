# Productos

Objetivo específico: Gestionar identidad y ficha maestra de productos.

Responsabilidad: Productos, dentro de Catálogo.
Estado: candidato funcional no desplegado. Incluye adapter HTTP, repositorio
sobre funciones SQL controladas, entrada Lambda y paquete reproducible.


## Contrato y estado de esta capa

Código: 2.3.4.1. Nombre/ruta: `2.3.4.1-products`. Objetivo y alcance: los descritos arriba; esta carpeta no amplía las responsabilidades de su módulo padre. Propietario funcional: dominio Ecommerce / Catálogo compartido; responsable nominal pendiente de asignación. Propietario de los datos: módulo que define sus entidades; no copiar datos de otros dominios.

Capa: backend. Dependencias: contexto autenticado, tenant y contratos del padre cuando correspondan; contratos adicionales pendientes de definición. Exclusiones: lógica y recursos de otros módulos; conectores técnicos fuera de Digital Sales. APIs/eventos/MCP: no declarar disponibles por existir esta carpeta; revisar implementación y contrato antes de consumir. Propuestas sin contrato confirmado permanecen pendientes.

Estado verificable: seis pruebas unitarias cubren listado sin Inventario, alta
idempotente, edición versionada, autenticación cerrada y errores sanitizados.

Validaciones: `python -m unittest discover` en `tests/`, generación/inspección
del ZIP y `scripts/validate_structure.py`. Pendiente: promoción y E2E DEV.

## Información pública ampliada del producto

Productos conserva referencia/SKU, barcode/EAN, marca, categoría y embalaje/factor existentes. Campos opcionales nuevos en `attributes.product_information`: `itf` (14 dígitos), `details`, `logistics`, `ingredients`, `allergens`, `nutrition` (texto con unidades/base), `technical_sheet_url` (HTTPS sin credenciales). Los textos admiten hasta 4000 caracteres; URL hasta 2048. El bloque vacío borra la información. No se interpretan HTML ni valores nutricionales ni se descarga el documento en el servidor. Los campos son públicos: no incluir información interna.

El formulario escribe por POST/PATCH existentes, con permisos, contexto tenant, versión y persistencia JSONB canónicos; no necesita nueva columna ni migración. La API valida el bloque antes de llamar al repositorio. El ITF se conserva como cadena para no perder ceros iniciales. Unidades por caja reutiliza unidad de embalaje y factor existente, sin segunda fuente. Caducidad disponible sigue siendo responsabilidad del stock/lote en Inventario: no existe un campo de catálogo que garantice caducidad del lote a entregar.

La ficha técnica se referencia mediante URL ya publicada; subida de PDF no incluida. La vista Smart Product Sheet sigue limitada a Salas; la edición de datos es compartida. Se añadieron pruebas de contrato y rechazo de datos inválidos; ejecución pendiente del propietario, junto con typecheck/lint/build.

Alta con precios decimales: el repositorio convierte el precio validado mediante `Decimal(str(price))` antes de llamar a `catalogo.producto_crear`, cuya firma espera PostgreSQL `numeric`. Evita enviar `float8` sin una sobrecarga compatible y no redondea ni cambia el precio. PATCH conserva el contrato JSONB existente. El handler rechaza precios no numéricos, booleanos, no finitos o no positivos antes de escribir. Se añadieron pruebas para 1.99, 0.01, enteros y precisión adicional; ejecución y despliegue pendientes de Andrea. No requiere migración ni altera las muestras existentes.

## Repositorio Standard candidato

products_api/dynamo_repository.py implementa listado, ficha, alta/actualización y
relaciones con marcas/proveedores bajo AdminContext (permiso canónico por petición).
Escrituras optimistas y auditoría atómicas, idempotencia de alta, importes Decimal.
No está seleccionado por el handler ni incluido el paquete shared en artefactos.
Pendiente conformidad de restricciones únicas externas, inicialización de stock,
colación runtime y errores HTTP antes de activar routing. Suite local: 19 tests
pasan, de ellos 5 del candidato. No acredita despliegue ni equivalencia completa.
