# Compras de Ecommerce (frontend) · pantalla retirada

Objetivo específico: mantener la pareja frontend/backend del módulo 2.3.7 que exige `scripts/validate_structure.py`.

Estado: la pantalla Catálogo > Orden de compra se retiró el 06-12-2026 (commit 5d1df7fe). Ya no hay código
de esta capa ni ruta `#/purchase-orders` en el Ecommerce.

El backend `backend/modules/2.3-ecommerce/2.3.7-purchases` y su Lambda `mastererp-<env>-ecommerce-purchases`
siguen en el repositorio. Quien lleva Ecommerce decide si se retiran también; al retirarlos, se borra esta carpeta.

## Contrato y estado de esta capa

Código: 2.3.7. Nombre/ruta: `2.3.7-purchases`. Capa: frontend. Sin código. Validaciones: `scripts/validate_structure.py`.
