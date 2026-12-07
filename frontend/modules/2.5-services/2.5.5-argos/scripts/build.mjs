import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = resolve(root, 'dist');
const shared = resolve(root, '../../../shared');
const shell = resolve(root, '../../../app-shell');
const fonts = resolve(root, '../../../modules/2.3-ecommerce/2.3.2-stores/storefront/public');
const finance = resolve(root, '../../../modules/2.2-finance/src');
const buildVersion = process.env.GITHUB_SHA || 'dev';

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
const html = (await readFile(resolve(root, 'index.html'), 'utf8'))
  .replace('../../../shared/ui/design-tokens.css', './shared/ui/design-tokens.css')
  .replace('../../../shared/ui/admin-application.css', './shared/ui/admin-application.css')
  .replace('../../../shared/ui/application-header.css', './shared/ui/application-header.css')
  .replace('../../../modules/2.2-finance/src/uonify-theme.css', './shared/ui/uonify-theme.css')
  .replace('../../../app-shell/src/shell.css', './shared/ui/shell.css')
  .replace(/(\.css|\.js)(?=["'])/g, `$1?v=${buildVersion}`);
await writeFile(resolve(output, 'index.html'), html);
await cp(resolve(root, 'src'), resolve(output, 'src'), { recursive: true });
const builtApp = resolve(output, 'src/app.js');
const appSource = (await readFile(builtApp, 'utf8'))
  .replace('../../../../shared/module-launcher/module-launcher.mjs', `../shared/module-launcher/module-launcher.mjs?v=${buildVersion}`);
await writeFile(builtApp, appSource);
await mkdir(resolve(output, 'shared/ui'), { recursive: true });
await cp(resolve(shared, 'ui/design-tokens.css'), resolve(output, 'shared/ui/design-tokens.css'));
await cp(resolve(shared, 'ui/admin-application.css'), resolve(output, 'shared/ui/admin-application.css'));
await cp(resolve(shared, 'ui/application-header.css'), resolve(output, 'shared/ui/application-header.css'));
await cp(resolve(finance, 'uonify-theme.css'), resolve(output, 'shared/ui/uonify-theme.css'));
await cp(resolve(shell, 'src/shell.css'), resolve(output, 'shared/ui/shell.css'));
await cp(resolve(shared, 'module-launcher/module-launcher.mjs'), resolve(output, 'shared/module-launcher/module-launcher.mjs'));

const themeFonts = resolve(output, 'shared/ui/uonify-fonts');
await mkdir(themeFonts, { recursive: true });
for (const font of ['JetBrainsMono-Regular.woff2', 'JetBrainsMono-Medium.woff2', 'JetBrainsMono-SemiBold.woff2']) {
  await cp(resolve(finance, 'uonify-fonts', font), resolve(themeFonts, font));
}

const fontDirectory = resolve(output, 'modules/2.3-ecommerce/2.3.2-stores/storefront/public');
await mkdir(fontDirectory, { recursive: true });
for (const font of ['Manrope-Regular.ttf', 'Manrope-Medium.ttf', 'Manrope-SemiBold.ttf', 'Manrope-Bold.ttf']) {
  await cp(resolve(fonts, font), resolve(fontDirectory, font));
}
console.log(`Argos frontend packaged in ${output}`);
