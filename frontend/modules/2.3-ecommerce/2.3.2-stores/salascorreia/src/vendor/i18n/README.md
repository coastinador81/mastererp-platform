# Locale resolution and translation batches

Platform shared frontend primitives. Ecommerce owns its actual messages in
`frontend/modules/2.3-ecommerce/src/messages`; this directory does not copy them.
No new dependencies, API, credentials, SQL, hosting or translation provider.

`locales.mjs` distinguishes the configured base language, enabled languages and
an optional user preference. Currency and country do not select the language.
The current Ecommerce packages cover `es-ES`, `es-VE` (same Spanish copy,
regional formatting) and `pt-PT`. This does not mean every screen in Uonify or
Ecommerce administration has been translated.

`translation-batch.mjs` exports original/target pairs and imports text without
replacing existing custom translations. It rejects different language pairs,
unknown IDs, modified originals, incompatible placeholders and oversized entries.
Rendering is plain React text, never HTML, JavaScript or a remote bundle.

Tests (run by the developer):
`node --test frontend/shared/i18n/*.test.mjs` from Platform.
Follow [frontend architecture](../../../docs/FRONTEND_ARCHITECTURE.md) and
[UX/UI](../../../docs/UX_UI_STANDARD.md).
