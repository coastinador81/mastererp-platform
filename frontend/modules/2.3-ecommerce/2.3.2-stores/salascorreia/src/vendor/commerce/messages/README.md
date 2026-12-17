# Ecommerce message catalogs

Owner: Ecommerce, Platform frontend. These packages are the source for migrated
Storefront UI text; consumers import `../message-catalogs.mjs`. They do not
translate product descriptions, categories, customer data or backend messages.
The technical original package language is independent from a customer's chosen
base language. Portuguese can be the original language in the editor/export.

The initial migration preserves existing copy: 431 static bilingual calls,
with stable IDs that include the original file/context to avoid conflating
identical words with different meanings. `es-VE` shares Spanish text with
`es-ES`; region-sensitive dates and money use the selected locale.

Store-specific custom text belongs to the existing versioned store configuration
at `configuration.localization.messages`. The read/write store APIs and their
permissions remain authoritative. Shared package text is not duplicated there
unless customized. Future languages need a reviewed package and availability
configuration before they are advertised.

The Storefront `scripts/extract-messages.mjs` migrates additional static
`storeCopy(portuguese, spanish)` calls when explicitly run with `--write`.
It does not translate unmarked/hardcoded text or call a translation provider.
`scripts/translations.mjs` handles local batches; it never publishes them.

Follow [frontend architecture](../../../../../docs/FRONTEND_ARCHITECTURE.md)
and [UX/UI](../../../../../docs/UX_UI_STANDARD.md).
