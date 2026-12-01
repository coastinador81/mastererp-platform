# 2.6.4 Agent builder — backend (Platform)

Código de la API de borradores del asistente **Crear agente**.

## Separación de capas

| Capa | Repo | Responsabilidad |
| --- | --- | --- |
| Infrastructure | `mastererp-infrastructure` | CloudFormation: DynamoDB, Lambda, Function URL, roles IAM/OIDC (`modules/2.6-agent-center/2.6.4-agent-builder/resources.yml`) |
| Platform (este) | `mastererp-platform` | Código Python + empaquetado + publicación del ZIP |
| Frontend | `frontend/modules/2.6-agent-center/agents-web` | UI; apunta a la Function URL con `?api=` |

No declarar CloudFormation aquí. Un YAML vacío o plantillas en Platform no crean recursos AWS.

## Código

```
lambdas/create-agent-api/   # handler lambda_function.lambda_handler
aws/package.mjs             # genera ZIP en dist/
aws/resources.*.json        # nombres/env de referencia (no son el stack)
```

Empaquetar:

```powershell
node backend/modules/2.6-agent-center/2.6.4-agent-builder/aws/package.mjs
```

## Publicar código (tras existir el stack en Infrastructure)

| Entorno | Workflow Platform | Función AWS |
| --- | --- | --- |
| DEV | `deploy-agent-builder-dev.yml` | `mastererp-create-agent-dev-api` |
| PROD | `deploy-agent-builder-prod.yml` | `mastererp-create-agent-api` |

Solo hacen `update-function-code` con el rol OIDC creado por el stack de Infrastructure.

## Front

```powershell
node scripts/preview_agents_frontend.mjs --port 5183
```

```
http://127.0.0.1:5183/?api=<FunctionUrl-del-stack>
```
