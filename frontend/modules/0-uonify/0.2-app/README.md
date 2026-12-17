# Aplicación Uonify

## Acceso central y contexto — activo en DEV

«Continuar con Google» e «Iniciar con correo» usan Cognito a través del backend.
Ecommerce distingue renovación, falta de membresía y errores temporales. Para
renovar abre el acceso central y conserva el destino. «Espacio y empresa» solo
selecciona el contexto autorizado por la API; ya no ofrece vincular o desconectar
MasterERP. Se retiran los clientes sin consumidores de esos controles antiguos.

Contrato y evidencia: `backend/modules/0-uonify/0.2-app/LOGIN_COGNITO.md` de Platform.
Las pruebas relevantes son `ConnectionRecovery.test.tsx`, `RealData.test.tsx`,
`OrdersWorkspace.test.tsx` y las de entrada y cierre de sesión en `modules/auth`.

Carpeta `0.2-app` de la capa frontend. Antes de trabajar aquí, leer el [README de `0-uonify`](../README.md): sus Reglas comunes valen también para esta carpeta y aquí no se repiten.

Objetivo específico: la interfaz web de Uonify en `https://dev.uonify.com`.

Responsabilidad: el espacio de trabajo con Uony (chat y voz) y la interfaz de las áreas de la sección 2 de las Reglas comunes, mientras no se separen en 0.2.x. Además, la web pública y la ayuda, que no son un área de esa tabla y siguen en `0.2-app` mientras el dueño no decida otra cosa.

Estado: copia exacta de la web aprobada que sirve dev.uonify.com, en git desde `c4954c2` (PR #8, 08-11-2026), con el mismo sha256 por fichero que el árbol aprobado; la media de más de 1 MiB queda fuera de git (`media-fuera-de-git.sha256`). Su puerta y su publicación manual están en `edge/` desde el PR #9 (`59ae0eb`). Fusionar aquí no publica nada: se publica a mano (ver «Publicación en dev.uonify.com»).

## Contrato y estado de esta capa

Código: 0.2. Nombre/ruta: `0-uonify/0.2-app` (`frontend/modules/0-uonify/0.2-app`). Propietario funcional: Uonify, cuyas decisiones toma el dueño (Product Owner). Propietario de los datos: el backend de `0.2-app`; la web no guarda datos de negocio y la sesión es una cookie del backend.

Capa: frontend. Correspondencia: `backend/modules/0-uonify/0.2-app` y, en infrastructure y database, `modules/0-uonify/0.2-app`. Dependencias: la API del backend de `0.2-app`, en el mismo origen (rutas relativas `/api` y el WebSocket de la voz, `/api/uony/live`); la publicación y la puerta, en `edge/` de esta carpeta; los recursos AWS, en infrastructure `modules/0-uonify/0.2-app`. Exclusiones: no importa nada de fuera de su carpeta (ni la raíz de `0-uonify`, ni `frontend/app-shell`, ni `frontend/shared`) y nada de fuera importa de ella. APIs/eventos/MCP: los que publique el backend de `0.2-app`; ninguno se da por disponible solo porque exista esta carpeta.

Estado verificable: en `dev` 59ae0eb hay 1583 ficheros: los 1564 de la web, con el mismo sha256 que el árbol aprobado (sin la media de más de 1 MiB), los 16 de `edge/`, `media-fuera-de-git.sha256`, este README y `.gitignore`. `publish-uonify-dev.yml:36` excluye esta carpeta (D5). dev.uonify.com sirve el dist que el dueño aprobó el 07-11-2026, publicado a mano.

Validaciones: Reglas comunes, sección 10, más `npm run check` y `npm run build` en verde (mientras `check:contract` falle, se sigue «Trabajo local»).

## Qué hay

Copia exacta del árbol aprobado del que sale el dist publicado: React 19, TypeScript 6 y Vite 8, con React Router, TanStack Query y zustand; pruebas con Vitest, Testing Library y MSW (`package.json`).

- Configuración: `package.json`, `package-lock.json`, `index.html`, `vite.config.ts`, `tsconfig.json`, `tsconfig.app.json`, `tsconfig.node.json` y `eslint.config.js`.
- `src/`: 1448 ficheros (741 `.ts`, 583 `.tsx`, 122 `.css` y 2 `.json`); los 5 `README.md` internos del árbol local no se subieron. `scripts/`: `check-lines.mjs`, `check-live-contract.mjs`, `prerender.mjs` y `export-uony-mark.mjs`.
- NEXUS · redes sociales (11-12-2026, `src/modules/social`): YouTube, TikTok, Instagram, Facebook, Threads, LinkedIn y X se conectan de verdad por OAuth en una ventana de la red (`/api/connections/social`). Mientras la red no apruebe la app de Uonify, su ficha dice «En revisión por la red» y no ofrece conectar. `useSocialNetworks` y `socialApi.publish` son el contrato que usa el menú «Publicar» de Estudio; publicar es siempre un clic del cliente.
- NEXUS reutiliza un único catálogo y patrón de tarjetas. Sus secciones «Métodos de envío» y «Métodos de pago» muestran proveedores externos y registran solicitudes de activación; no acreditan todavía adaptadores, credenciales ni transacciones reales.
- El Admin admite el dominio corporativo y excepciones externas nominativas; no abre dominios
  completos. El backend sigue autorizando únicamente filas activas de `admin_users` y exige
  código por correo más 2FA.
- `public/`: 104 ficheros, todos por debajo de 1 MiB salvo `assets/vendor/model-viewer-4.3.1.min.js`, que es código: está en git con su licencia (`model-viewer-LICENSE.txt`) y figura en la lista de excepción. Vite copia `public/` tal cual al dist, así que todo lo que esté ahí se publica: ni previews ni maquetas.
- La media de más de 1 MiB (37 ficheros: 30 PNG, 6 GLB y 1 MP4; 139 MiB) no está en git: vive en el bucket de la web y `media-fuera-de-git.sha256` guarda su sha256. Para un build completo, se restaura en su ruta y se comprueba con `shasum -a 256 -c media-fuera-de-git.sha256`. Esos 37 ficheros nunca se añaden a git.
- `edge/`: la puerta (`gate-default.js`, `gate-api.js` y su generador `build_gate.mjs`), las páginas legales sin JS (`edge/public-pages/`), la publicación (`upload_dist.mjs`, `deploy_edge.mjs`, `run_test_function.mjs` y `set_gate_credentials.sh`) y sus pruebas (`test_gate.mjs` y `test/`).
- No están en git `node_modules/`, `dist/`, los `.env*` (solo podría entrar un `.env.example` con valores falsos), los artefactos de QA `__qa_*`, ni `AGENTS.md`, `CONVENTIONS.md`, `README.md` ni `docs/` del árbol local: sus reglas vigentes están en este README.
- En `0.2-app` ninguna carpeta empieza por un dígito ni se llama `screens` (Reglas comunes, sección 11; comprobado en `dev` 59ae0eb).
- Antes del PR, desde `0.2-app`: `git ls-files public | while read -r f; do [ "$(wc -c < "$f")" -gt 1048576 ] && echo "$f"; done` solo puede devolver la librería de la lista de excepción.

## Trabajo local

- `npm ci` y `npm run dev`: http://127.0.0.1:5173, puerto fijo; `/api` y su WebSocket van por proxy a la API local en `127.0.0.1:8000` (`vite.config.ts`). `npm run preview` sirve en 127.0.0.1:4173. Servidores locales, solo en 127.0.0.1.
- `npm run check` encadena `check:lines`, `check:contract`, `typecheck`, `lint` y `test` (Vitest, 244 ficheros de prueba). Tiene que quedar en verde antes de dar algo por hecho y antes de cada PR.
- Mientras `scripts/check-live-contract.mjs` no apunte al backend de `0.2-app` (Pendientes), `npm run check` falla en `check:contract`. Ese ajuste va en un PR propio, antes que cualquier otro cambio de la web. Hasta que se fusione, antes de cada PR se pasan `npm run check:lines`, `npm run typecheck`, `npm run lint` y `npm run test`; el PR dice que `check:contract` está pendiente, y no se cambian `LIVE_WORK_INTENTS` ni el `Action` del backend.
- `npm run build` = `tsc -b` + `vite build` + prerender de la web pública (`postbuild`, `scripts/prerender.mjs`), que escribe además `robots.txt` y `sitemap.xml`.

## CI de la web (`uonify-web-ci.yml`)

Paso F1.3 del plan F1. `.github/workflows/uonify-web-ci.yml` comprueba, compila y prueba esta carpeta desde git en cada PR a `dev` abierto desde este repo y en cada push a `dev` que la toque (salvo este README) o que toque el propio workflow. Corre en `ubuntu-24.04` (x64) con `contents: read`, sin AWS, sin secretos y sin publicar nada. Hasta su primera ejecución en verde y un ensayo de publicación con su artefacto, «Trabajo local» y «Publicación» siguen igual.

- Secciones 8 y 10 de las Reglas comunes, sin enseñar nunca el texto: `git diff --check` y 500 líneas en lo que cambia; en el árbol entero y en cada commit del cambio, rutas con comillas o caracteres de control, enlaces y submódulos, ficheros prohibidos (también comprimidos), binarios fuera de `public/` y los patrones de la sección 8, que solo dejan en aviso una clave de prueba de Stripe dentro de una prueba (`__tests__/` o `*.test.*`); avisos para revisar a mano en las líneas añadidas, los mensajes de commit y el cuerpo del PR. Un push a `dev` que no parte de la `dev` anterior (forzado) da error.
- Después: el árbol (`public/` sin nada de más de 1 MiB salvo la librería de D3, la media de `media-fuera-de-git.sha256` ignorada y fuera de git, ninguna carpeta con dígito inicial ni `screens`); `npm ci --ignore-scripts`, `check:lines`, `typecheck`, `lint` y `test`; el build con la receta de «Variables de compilación»; `build_gate.mjs --root-gated --write`, que tiene que dejar `edge/` igual que en git; `test_gate.mjs`, todas en verde (82 hoy), y, si cambia la lógica de `edge/` (no el bloque GENERATED ni `public-pages/`) o el workflow, `test/mutants.mjs` (70 hoy). Un fallo no oculta las comprobaciones que no dependen de él.
- Identificadores internos (paso 2 de la arquitectura, 21-11-2026): tras el build, `scripts/check-internal-ids.mjs` prueba sus casos trampa. Después falla si el dist lleva alguna de estas cosas, salvo con una excepción vigente en `scripts/internal-ids-allowlist.json` (valor exacto, motivo y fecha «hasta»):
  - un id crudo del catálogo de modelos (`ModelId` de `backend/…/creative_google_capabilities.py`), que también dispara esta CI;
  - un sha256;
  - una ruta o un host de almacenamiento (`gs://`, `s3://`, Cloud Storage, S3);
  - el número de la cuenta de AWS o un id de proyecto `uonify-<hex>`;
  - un campo interno (`planSha256`, `googleCloudProjectId`, `assistantNotes`, importes en dólares).

  Falla también si publica mapas de código fuente, o si el lector del catálogo no puede leer algún miembro. Una excepción caducada falla; una sin uso, avisa; y cada hallazgo tapado sale como aviso informativo con su fichero. Para el almacenamiento y la cuenta, el valor es el nombre entero (bucket, host o dominio), así que una excepción no tapa otros nombres de la misma cuenta. Hoy son 9:
  - `assistantNotes`, con fecha dura el 15-12-2026: es el paso 2b, y si no ha llegado, la CI cae.
  - 4 hasta el 31-12-2026: el id crudo de Veo, que quita el contrato v1 del Estudio (C3); los importes en dólares de la página Proveedores de la consola (`spentUsd` y `monthlyCapUsd`), y el host de S3 inventado de los mocks de A+.
  - El dominio de Cognito del equipo para iniciar sesión, que lleva el número de la cuenta y el usuario ve al entrar. Se revisa cada seis meses.
  - Las 3 huellas públicas de los textos de consentimiento, que se revisan cada año.

  Es una red contra descuidos, no un cortafuegos: no ve lo que la API manda en ejecución (la fuga de `pim-video` con un id desconocido es de esas). El primer run (21-11-2026) mostró además que el build de producción emite como trozo descargable los datos simulados (MSW, `shared/mocks/browser.ts`) aunque no los ejecute: sacarlos va en su propio PR, con su puerta. El workflow ya tiene 498 líneas: lo que se añada va en `scripts/`.
- Si la puerta de git no coincide con el dist, CI genera el artefacto `puerta-regenerada` (3 días) con un parche de la puerta y sus variantes legales. Descárgalo con el ID que aparece en el resumen de CI, revisa el diff y comprueba con `git apply --check puerta-regenerada.patch` que aplica a la rama del PR. Después aplícalo con `git apply puerta-regenerada.patch` y súbelo para correr CI otra vez. El dueño o cibersegurity revisa que la raíz siga protegida, las legales queden sin JavaScript de la app y los assets públicos no incluyan JavaScript.
- Sin pasar, exactamente 2 pruebas: la e2e de `conversationCards.contract.e2e.test.ts`, que solo corre con una URL viva, y «cada imagen, modelo y vídeo del ejemplo existe con su peso y sus medidas» (`src/modules/catalog/__tests__/sampleProduct.test.ts`), que mide 3 GLB y 1 MP4 que no están en git; esta se arregla en su propio PR, que quita también la omisión del workflow.
- Pendiente: no pasa `check:contract` («Pendientes»). Hueco conocido: un cambio solo de `backend/modules/0-uonify/0.2-app/app` no lanza esta CI, aunque `test_gate.mjs` lee esa carpeta.
- Entorno fijo: Node 24.20.0, `TZ=Europe/Madrid`, Vitest con 2 procesos y sin caché. Solo para `test_gate.mjs` instala zsh y hace de `/bin/sh` un bash, como en macOS.
- En cada push a `dev` en verde deja el artefacto `uonify-web-dist` (7 días; si caduca, «Re-run all jobs» de esa ejecución, hasta 30 días, o un commit en esta carpeta): `dist/` sin la media de fuera de git, `dist.sha256`, `ficha.json` (commit, origen, huella de la puerta y pruebas) y `media-fuera-de-git.sha256`. Está pensado para sustituir los pasos 1 a 3 de «Publicación en dev.uonify.com», pero no demuestra su origen: antes de usarlo hay que elegir la ejecución por su ID y comprobar con la API de GitHub que es este workflow, en un push a `dev`, en verde y con el commit de la ficha; que el sha256 del zip es el `digest` del artefacto, y que en ese commit el workflow es el aprobado.

## Reglas de la web

Normas del dueño para su frontend, que se suman a las Reglas comunes.

- Conversación primero: todo se inicia, completa y revisa desde el chat de Uony. Las preguntas ordinarias van en texto; un formulario, solo si el cliente lo pide o hace falta una selección estructurada. Conexiones, revisiones y aprobaciones, con tarjetas o diálogos en ese contexto; las autorizaciones externas vuelven al hilo. Los módulos son una vista manual opcional sobre los mismos datos: ningún flujo obliga a ir a un módulo ni presenta como real lo simulado.
- La consola interna reutiliza `/admin/clientes`: el alta asistida registra contacto, módulos y evaluación, muestra la recomendación de perfil y no crea una identidad, una instalación ni recursos AWS antes de las aprobaciones correspondientes.
- Preguntas y progreso de Uony: un solo indicador activo sobre el compositor; una pregunta guardada se reabre tras comprobar su vigencia por GET; una ejecución nunca se repite sola, y un resultado desconocido exige aceptar el posible consumo adicional antes de repetir.
- Aspecto: además de la sección 9 de las Reglas comunes, una aprobación funcional no autoriza a rediseñar, y volver a un aspecto anterior no autoriza a crear otro.
- Marca: la IA se llama Uony; sus acciones dicen «… con Uony» y llevan `<Icon name="uony">`; aqua solo para lo que hace Uony; un solo botón sólido por vista; colores solo con los tokens de `src/shared/styles/tokens.css`, sin hex sueltos en CSS nuevo.
- Textos definitivos en español de España, sin notas de «pendiente de revisión». Preguntas en lenguaje llano. Identificadores, rutas de datos, hashes, versiones y expresiones de validación no se muestran.
- Aclaraciones opcionales con `InformationDisclosure` (`@/shared/ui`), cerrado por defecto. Siempre visibles: errores accionables, costes antes de confirmar, condiciones de consentimiento y revisión de envíos.
- Accesible (roles y nombres correctos, foco visible y devuelto al cerrar diálogos, `prefers-reduced-motion`) y responsive de 360 px a escritorio, sin scroll horizontal.
- Sin indexar hasta el lanzamiento: `index.html` lleva `noindex, nofollow` y el prerender escribe un `robots.txt` con `Disallow: /`. Solo `VITE_INDEXING=true` lo abre, y eso llega con el lanzamiento, que decide el dueño.
- Datos: toda llamada pasa por `@/shared/api/client` con rutas relativas a `/api`. Estado de servidor con TanStack Query; de interfaz, con React, y zustand solo si lo comparten componentes lejanos.
- MSW solo en pruebas o con `VITE_USE_MOCKS=true` explícito; nunca sustituye a una operación real que falla.
- Nada valioso en el navegador (Reglas comunes, sección 8): tampoco claves ni tokens de terceros, porque la sesión es una cookie del backend. Toda variable `VITE_*` acaba en el JavaScript que se descarga.
- Estructura: `src/app` (arranque, proveedores y router; no se toca para añadir un módulo), `src/shared` (cliente HTTP, kit `ui`, estilos…) y `src/modules/<módulo>`, cuyo `index.ts` es su única puerta. Un módulo solo importa otro por su `index.ts` (ESLint lo impide) y `shared/` no importa de `modules/`. Rutas y simulaciones se registran solas con `import.meta.glob`.
- Código: TypeScript estricto (`tsconfig.app.json`), `any` solo con un comentario que lo justifique; un componente por archivo; lógica pura en `model/` con pruebas; llamadas en `api/`; comentarios breves en español que expliquen el porqué.
- 500 líneas: `npm run check:lines` comprueba los `.ts`, `.tsx` y `.css` de `src/`, y ESLint `max-lines`, el TypeScript. `scripts/`, `edge/` y `public/` se comprueban con la orden de la sección 10 de las Reglas comunes.
- Contrato de voz: `npm run check:contract` exige que cada acción de `Action` en el backend (`app/uony_semantic_decision.py`) esté en `LIVE_WORK_INTENTS` (`src/modules/workspace/api/liveTransport.ts`); si falta una, el navegador toma el aviso por un error de protocolo y corta la voz. Un cambio en cualquiera de los dos lados pasa este check en el mismo PR.
- Aceptación: el recorrido completo se demuestra desde el chat de Uony, sin exigir ir al módulo; el modo manual comparte datos y permisos, volver o recargar conserva el trabajo, y los errores o reintentos no duplican operaciones.
- Tarjeta del vídeo desde texto (decisión del dueño del 02-12-2026, «Sí, solo el clic»): solo el clic del cliente en «Crear» crea el vídeo y gasta; si escribe «sí», no se crea nada y Uony le recuerda que pulse «Crear». «Crear» se queda en la tarjeta de vídeo más reciente del hilo (la última «Para crear», tenga precio o no) mientras su precio siga valiendo, aunque el cliente escriba después, y con él su «Reintentar» si el clic falla sin coste; las anteriores conservan su precio, sin «Crear». Si el precio caduca, la tarjeta pide uno nuevo en vez de dejar un «Crear» que no hace nada. La tarjeta del vídeo terminado no ofrece «Publicar» (hoy no haría nada), tampoco en su vista ampliada, y avisa de que Drive puede tardar unos minutos en dejar el vídeo listo para verse. Las demás acciones de la tarjeta de vídeo y las del resto de tarjetas del Estudio solo van en el último mensaje.

## Identidad visual: excepción del dueño

- El [estándar UX/UI](../../../../docs/UX_UI_STANDARD.md) es la referencia de las interfaces administrativas de los módulos de MasterERP (`:7`). Para Uonify/chat, POS y la tienda admite otra composición, pero pide reutilizar su identidad y sus componentes compatibles (`:11`), y los README no definen otra identidad visual (`:3`; `AGENTS.md:60`).
- Excepción del dueño, según `AGENTS.md:32`: `0.2-app` conserva la identidad que él aprobó, no la de la guía (Inter alojada en el proyecto, fondo `#F6F8FC`, menú blanco, texto `#4B5563`, tablas de 14 px en `#667085`). Alcance: solo esta carpeta; la app integrada de la raíz sigue el estándar. Aquí no se importan las hojas `--finance-*` ni la clase `.finance-app` (`:50`).
- Identidad aprobada: la de `src/shared/styles/tokens.css` (colores, radios y tipografía) y las fuentes que carga `index.html`; sus valores no se copian aquí (`docs/UX_UI_STANDARD.md:3`).
- Canon (dueño, 08-11-2026): el [manual de identidad corporativa](../identidad-corporativa/Uonify_Identidad_Corporativa.pdf) rige todo lo visual de esta carpeta y prevalece sobre la guía (Reglas comunes, sección 3). Antes de tocar diseño o UX/UI se lee; no se inventan diseños, estilos ni patrones nuevos; lo que el manual no cubra lo decide el dueño, y un cambio visual que no lo cumpla no se fusiona.
- Lo aprobado es la web que sirve hoy dev.uonify.com: cualquier cambio visual cumple el manual y necesita antes la aprobación del dueño (Reglas comunes, sección 9).

## Variables de compilación

| Variable | Qué hace | Receta del dist aprobado |
| --- | --- | --- |
| `VITE_SITE_URL` | URL canónica del prerender, `robots.txt` y `sitemap.xml` | `https://dev.uonify.com` |
| `VITE_INDEXING` | `true` abre la indexación | Quitada del entorno |
| `VITE_USE_MOCKS` | `true` activa MSW en el navegador | Quitada del entorno |
| `VITE_API_BASE` | Base de la API; por defecto, `/api` | No la fija |
| `VITE_REVIEW_MODE` | `true` solo en la versión de revisión de OpenAI: etiqueta «Simulado» | No la fija |

El dist aprobado se compiló con `VITE_SITE_URL=https://dev.uonify.com npm run build` y sin `VITE_INDEXING`, `VITE_USE_MOCKS` ni `VITE_ESTUDIO_CLIP_WIRING` en el entorno (40 páginas prerenderizadas, noindex). Desde el 01-12-2026 la web ya no lee `VITE_ESTUDIO_CLIP_WIRING` ni `?estudio=clip`: la tarjeta «Para crear» del vídeo llega con el turno escrito de Uony y no queda ninguna entrada escondida. Vite lee además los `.env*` de la carpeta, que no están en git y pueden fijar cualquiera de ellas; un clon de `dev` no tiene ninguno, y la orden del paso 2 de «Publicación» las fija de forma explícita.

## Publicación en dev.uonify.com

El workflow **Publicar Uonify DEV** permite publicar con un solo disparo desde
`dev` como `uonify`. Elige **web**, **api** o **ambas**. Cada modo
busca únicamente las CI correspondientes al commit de `dev`. La web usa el
artefacto `uonify-web-dist` y la API usa la imagen existente por digest. En modo
API, la publicación comprueba `/api/health` después del despliegue.

Configuración inicial del entorno `uonify-dev-release` en Platform:

- Limitar ramas de despliegue a `dev` y configurar el rol OIDC de
  `mastererp-infrastructure/modules/0-uonify/0.2-app/ops/release-role.yml`.
  Guardar su ARN en `UONIFY_DEV_RELEASE_ROLE_ARN`.
- Para publicar la API, fijar `UONIFY_DEV_INFRA_REF` al commit aprobado de
  Infrastructure que incluye el modo SSM de solo documentos existentes. Guardar
  una credencial de solo lectura de ese repo en `UONIFY_INFRA_READ_TOKEN`.
- La verificación usa el destino de los scripts de publicación (`dev.uonify.com`).
  El cambio de dominio a `ai-dev.uonify.com` se coordina aparte.

Publicación manual desde el clon de `dev`, con el perfil AWS del dueño:

1. Media: restaurar los ficheros de `media-fuera-de-git.sha256` desde el bucket `uonify-dev-web-277352717693` (clave = ruta sin `public/`) y comprobarlos con `shasum -a 256 -c media-fuera-de-git.sha256`.
2. `npm ci` y, sin `VITE_USE_MOCKS` ni `VITE_INDEXING` en el entorno, `VITE_SITE_URL=https://dev.uonify.com npm run build`.
3. Puerta: `node edge/build_gate.mjs --dist dist --root-gated --write`; si cambian `edge/gate-default.js` o `edge/public-pages/`, van por PR. Después, `node edge/test_gate.mjs`, con `GATE_DIST`, `GATE_FRONT_SRC`, `GATE_BACKEND_SRC` y `GATE_ACORN` apuntando a `dist`, `src`, `backend/modules/0-uonify/0.2-app/app` y `node_modules/acorn`: tiene que dar 82/82.
4. Ensayo, sin `--apply`: `node edge/upload_dist.mjs --dist dist`, lo mismo con `--root`, y `node edge/deploy_edge.mjs legal`.
5. Publicar: `node edge/upload_dist.mjs --dist dist --apply`; si cambió la puerta, `node edge/deploy_edge.mjs functions --apply` y `publish --apply`; después, `upload_dist.mjs --dist dist --root --apply` y `deploy_edge.mjs legal --apply`.
6. Verificar: `node edge/deploy_edge.mjs verify` y prueba por la UI real, con evidencia (Reglas comunes, sección 9).

- Solo en `https://dev.uonify.com`, detrás de la puerta de acceso de DEV: el JavaScript de la app nunca queda público. Se publica con el workflow de release de Uonify o con el perfil del dueño.
- Orden con el backend del vídeo desde texto (pieza 5, rama `uonify/paso-video-uony`): esta web se publica antes que ese backend, o en la misma ventana. La web publicada hoy copia del historial el mensaje entero y, al recargar, pintaría la tarjeta de ese backend con la suya antigua: un «Crear» que manda «Sí, crea la pieza.» al chat y el «o contesta «sí»».
- Excepción del dueño del 10-11-2026, ya cerrada:
  - Para un demo abrió DEV a cualquiera: la puerta de la web en vivo dejaba pasar todas las páginas (un cambio a mano del equipo) y `API_OPEN = true`.
  - El 11-11-2026 ordenó volver a cerrarlo: «devuelve el candado que tenía». Se desplegaron las dos funciones de este repo (`deploy_edge.mjs functions` y `publish`), con `API_OPEN = false` y la puerta de la web de git.
  - Si se vuelve a abrir, ver el historial de este apartado.
- `upload_dist.mjs` comprueba cada objeto que sube (sha256, tipo y caché) e invalida la caché de CloudFront. No sube el chunk de MSW (`assets/browser-*.js`), `mockServiceWorker.js`, los `.md` ni `.DS_Store`.
- `upload_dist.mjs` publica `_deploy/uonify-dist-manifest-v1.json` solo después de comprobar todas las escrituras. Los despliegues siguientes comparan ese contrato en una lectura y revisan en paralelo únicamente diferencias; la primera ejecución y `--verify-all` auditan todos los objetos con concurrencia limitada. El manifiesto no autoriza borrados y la comprobación posterior a cada subida sigue siendo obligatoria.
- Se niega a subir si la puerta no se generó para ese dist (`build_gate.mjs --check`): si cambian las rutas prerenderizadas o lo que piden las páginas públicas, primero se regenera y se publica la puerta.
- La portada (`index.html` raíz) solo se sube con `--root` y con la puerta cerrando ya «/».
- Las credenciales de la puerta las pone solo el dueño, con `edge/set_gate_credentials.sh`; los cambios de la distribución se hacen con `edge/deploy_edge.mjs`.
- Retorno OAuth de Amazon (AMZ-11, 10-12-2026): `/integrations/amazon/*` va al mismo origen que `/api/*`, detrás de `gate-api.js`, solo GET y HEAD (`distribution --apply`). Lo atiende el servicio `amazon-gateway` del host (infrastructure). Al añadirlo, `deploy_edge.mjs` se partió (D3) en `deploy_edge_config.mjs` (contrato de la distribución), `deploy_edge_verify.mjs` (verify) y `deploy_edge_io.mjs` (salida sin secretos); `test/mutants.mjs` los muta con las claves c, v y o.
- ⚠ Publicar nunca borra del bucket: la media pesada solo vive allí, y el bucket guarda versiones.

## Excepción de 500 líneas de esta capa (D3)

Lista cerrada (reglas en la sección 3 de las Reglas comunes), con los dos ficheros de `edge/` que llegaron sin partir:

| Fichero | Líneas | Motivo |
| --- | --- | --- |
| `public/assets/vendor/model-viewer-4.3.1.min.js` | 1118 | Librería de terceros minificada (`@google/model-viewer` 4.3.1), copia exacta; su sha256 empieza por `283b06723846` |
| `edge/test_gate.mjs` | 965 | ⚠ Fuera de D3 por la letra: no es copia exacta (en DEV, `ce8725c2d73a`; al llegar aquí, `8d680682715c`: solo cambiaba el usuario de prueba, ahora ficticio) y entró sin partir (en infrastructure con el PR #4; aquí, con el PR #9). `6c3da06` (10-11, `API_OPEN`) lo cambió sin partirlo: de 939 a 965 líneas (hoy `f87b7635898d`). Se parte en el siguiente cambio de `edge/` |

La librería no se edita: para cambiar de versión no entra otro fichero de más de 500 líneas, y cómo cargarla se decide con el dueño (`@google/model-viewer` ya está en `package.json`). En `src/`, `scripts/` y el resto de `edge/`, ningún fichero pasa de 500 líneas (comprobado en `dev` 59ae0eb). `package-lock.json` (4688 líneas) es un fichero de bloqueo generado y no cuenta (`docs/DEVELOPMENT_STANDARD.md:5-7`).

## Pendientes

- `scripts/check-live-contract.mjs:8` lee `../../backend/app/uony_semantic_decision.py`, que desde `scripts/` no existe: hoy `npm run check` falla en `check:contract`. Se corrige en un PR propio, antes que cualquier otro cambio de la web, para que lea `../../../../../backend/modules/0-uonify/0.2-app/app/uony_semantic_decision.py` (desde la raíz del repo, `backend/modules/0-uonify/0.2-app/app/uony_semantic_decision.py`).
- ⚠ `edge/test/fixtures/e4n1-config.json` es la copia real de E4N1 del 07-11 (sin el secreto de origen, que aún no existía): hay que sustituirla por una sintética (Reglas comunes, sección 8). La leen `edge/test/deploy_tests.mjs:20` y `:260`.
- `edge/test_gate.mjs` llegó con una línea cambiada y sin partir: se parte en el siguiente cambio de `edge/` (excepción de 500 líneas, arriba).
- Confirmar con el dueño que el nombre y el correo de `src/modules/settings/mocks/store.ts:28` son ficticios; si no lo son, se sustituyen por datos de `example.test` en un cambio propio. Los datos simulados usan siempre dominios reservados (`example.test`).
- Los 5 `README.md` internos de `src/` y los 5 `.md` de `public/` del árbol aprobado no se subieron: decide el dueño si entran.
- Acceso: DEV usa Cognito para Google y correo con una sesión en cookie del backend; contrato y estado comprobado en `backend/modules/0-uonify/0.2-app/LOGIN_COGNITO.md`.
- El lanzador del equipo enlaza su «Chat principal» a `https://dev.uonify.com/` (`frontend/shared/module-launcher/module-launcher.mjs:3` y `2.2-finance/src/UonifyChatLink.jsx:5`): qué ve ese usuario al llegar a la puerta de DEV lo decide el dueño con el arquitecto.
- La fecha de vigor de los textos legales (`FECHA_VIGOR`, `src/modules/public-site/components/legal/legalData.ts`) es la del día en que se publica la web con el apartado 3.2 del Estudio y el 8.3 de las Condiciones: la decisión del dueño del 02-12-2026, solo su clic en «Crear» crea y gasta (ver «Reglas de la web»). Es global y re-data todos los textos legales (decisión de Legal del 03-12-2026). Con ella sube la versión de consentimiento `terms` en la web (`src/modules/auth/model/legal.ts`) y en el servidor (`backend/modules/0-uonify/0.2-app/app/onboarding.py`, `DOCUMENTS`). Las tres versiones del paso «Condiciones» tienen que ser idénticas en los dos sitios o el alta da 409, y lo comprueba `src/modules/auth/__tests__/consentVersionsContract.test.ts`. `privacy` se queda en la del 09-11-2026. Publicar y borrar siguen con la regla del 22-10-2026 (el botón, o un «sí» claro mientras la tarjeta está a la vista, según el apartado 8.3). Por eso la tarjeta «Para publicar» (`src/modules/workspace/components/ConversationEstudioCard.tsx:203`) conserva su «o contesta «sí»».


## Aplicaciones manuales y preparación de Uony

Las rutas de módulos del espacio no exigen completar Google Cloud, facturación
de Google ni activación de Uony. Conservan sesión y las autorizaciones del
módulo/empresa en sus APIs; el catálogo visual no concede permisos. El lanzador
permite salir de la preparación hacia aplicaciones autorizadas. Tras login se
respeta el servicio pendiente, y recargar un módulo conserva su destino.
El acceso a la conversación sigue comprobando la activación y el acceso de Uony:
el compositor compartido muestra Configurar Uony sin bloquear el módulo manual.
No se falsifica profileComplete ni se conceden periodos o membresías. Baja
pendiente conserva su bloqueo. Los servicios que ejecuten IA mantienen sus
requisitos y validaciones de backend; una pantalla accesible no los exime.

Cambio preparado, no publicado ni probado en navegador. Ejecutar typecheck/lint,
las pruebas de activación, conversationAccess, manualConversationAccess,
workspaceAccess, liveServices, model y pruebas de retorno de autenticación.
Backend también cambia: publicar solo web deja el bloqueo antiguo en los proxies.

Corrección de CI del acceso manual (run 48881843185): aplicado el parche `puerta-regenerada` generado para 076499035ad2b866a95b102df818f2504abd4047, manteniendo `ROOT_PUBLIC=false` y `LEGAL_NOJS=true`. Actualizadas las expectativas de recarga de Nexus y del texto del lanzador. Las pruebas de scroll, primera intención y seguimientos aíslan el control de acceso para probar su comportamiento específico; `manualConversationAccess.test.tsx` conserva la comprobación real del control de acceso del compositor. Pruebas y compilación pendientes de ejecución por Andrea; solo se comprobó `git diff --check` en esta revisión.


### Apariencia del espacio: claro y oscuro

El botón de sol/luna de la cabecera cambia la apariencia sin modificar la sesión,
el tenant ni los permisos. La preferencia se guarda únicamente en este navegador
(`uonify.appearance`); sin elección previa se respeta el tema del sistema. Si el
almacenamiento está bloqueado, el cambio funciona durante la sesión de la página.
El tema se limita al espacio de trabajo y se retira al salir a las páginas públicas.
Los colores se centralizan en `src/modules/workspace/styles/appearance.css`,
utilizando los tokens compartidos; no se invierten imágenes ni archivos del usuario.
Este cambio requiere compilar y publicar el frontend para estar disponible en DEV.

Compatibilidad de acceso por correo: si `/api/auth/config` anuncia `emailMode: redirect`, se muestra «Iniciar con correo» aunque una versión del backend omita `email` en `providers`. Usa la ruta Cognito existente `/api/auth/email/entrar`; no activa el flujo de códigos ni modifica permisos o validación de sesión. Prueba integrada parametrizada para ambas respuestas. Pendiente ejecución y publicación.

Entrada independiente de IA: las cuentas autenticadas con perfil Uony pendiente y sin petición de conversación aterrizan en `/espacio/aplicaciones`. Conserva los destinos explícitos de módulos y el onboarding cuando existe una petición a Uony. El lanzador reutiliza el catálogo efectivo, el selector de espacio/empresa y las APIs de autorización existentes; no marca el perfil como completo ni acepta condiciones en nombre del usuario. La ruta se clasifica como página manual, sin compositor. Pruebas de rutas y entrada añadidas; validación pendiente de Andrea.

Corrección de puerta DEV (run 49324171981): la regeneración local debe usar la misma receta que CI, `VITE_SITE_URL=https://dev.uonify.com npm run build`, seguida de `node edge/build_gate.mjs --dist dist --root-gated --write`. Un build sin esa variable usa el canónico de producción y cambia las variantes legales y la huella, aunque los assets públicos sean iguales. Aplicado el parche generado por CI sobre a652e1f1; no se cambian `ROOT_PUBLIC=false`, `LEGAL_NOJS=true` ni la lista pública de recursos. Esta revisión comprueba el parche y `git diff --check`; no ejecuta otro build ni publicación.


## Idioma de cliente y administración — integración inicial

La conexión ERP recibe `localization.baseLocale` y `preferredLocale` desde el
contexto autorizado. `shared/i18n` aplica preferencia explícita del navegador
(por cuenta ERP y tenant), preferencia individual del servidor y finalmente
idioma del tenant. La selección no modifica país, moneda, empresas ni permisos.
El cambio de identidad limpia el contexto activo sin borrar preferencias de
otras cuentas. No se copia el idioma del tenant al ajuste global del dispositivo.

Se incorporan catálogos comunes es-ES, es-VE y pt-PT. Se migran navegación de
Ecommerce, selector de espacio/empresa y mensajes de acceso; el marco privado
actualiza `document.lang`. Configuración aplica el idioma devuelto al guardar.
La preferencia del selector del pie sigue siendo local; no se inventa un nuevo
endpoint de perfil ni se afirma que toda la administración esté traducida.
Quedan pantallas internas, mensajes backend y la web pública fuera de esta
migración parcial. Inglés continúa deshabilitado.

Validaciones pendientes: typecheck, lint, pruebas i18n/contexto, LanguageGlobe,
ConnectionRecovery, RealData y OrdersWorkspace. Al preparar publicación, compilar
con `VITE_SITE_URL=https://dev.uonify.com` y regenerar la puerta existente.

## Gestión NEXUS dentro del espacio Uonify

Stripe y PayPal reutilizan el panel canónico de `0.3-nexus` dentro de `/espacio/nexus`. Las consultas y acciones pasan por `/api/nexus/v1/companies/{company}/nexus/payment-providers`; el servidor conserva las credenciales ERP, comprueba selección activa y permiso `uonify.connections.manage`, y deja la autorización final a NEXUS. No exige contratar Ecommerce para administrar la conexión. Las URLs registradas en el proveedor conservan la entrada de compatibilidad NEXUS, que deriva exclusivamente los campos del retorno a Uonify; ambas webs deben publicarse. Los transportistas sin adaptador siguen identificados como no disponibles y remiten a Entrega por tienda para modalidades existentes.

Las consultas NEXUS de elegibilidad y conexión se conservan en memoria por cuenta, tenant y empresa: 5 minutos de vigencia y 30 de retención sin observadores. Reabrir el panel reutiliza la consulta; Actualizar fuerza la lectura. PayPal comparte esta caché y sus operaciones actualizan la proyección; no hay persistencia de credenciales en el navegador. Solo las lecturas reintentan dos veces errores transitorios de red/408/502/503/504; el retorno de Stripe no reintenta su operación de autorización. El panel integrado usa botones del kit Uonify y permisos expandibles, manteniendo una implementación compartida.
