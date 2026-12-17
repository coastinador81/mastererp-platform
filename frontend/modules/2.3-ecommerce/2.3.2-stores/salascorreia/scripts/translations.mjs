/** Offline JSON batches. Never calls AWS, an API or a machine translation service. */
import { readFile, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { exportTranslationBatch, importTranslationBatch } from '../src/vendor/i18n/translation-batch.mjs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const [command, ...args] = process.argv.slice(2);
const option = name => {
  const index = args.indexOf(name);
  if (index < 0 || !args[index + 1] || args[index + 1].startsWith('--')) throw new Error(`Missing ${name}`);
  return args[index + 1];
};
const readJSON = async filename => JSON.parse(await readFile(filename, 'utf8'));
const source = option('--source'), target = option('--target'), output = option('--out');
const catalogs = {};
for (const locale of ['es-ES', 'pt-PT']) catalogs[locale] = await readJSON(path.resolve(root, `src/vendor/commerce/messages/${locale}.json`));
catalogs['es-VE'] = catalogs['es-ES'];
const existing = args.includes('--existing') ? await readJSON(option('--existing')) : {};
let result;
if (command === 'export') result = exportTranslationBatch(catalogs, source, target, existing);
else if (command === 'import') result = importTranslationBatch(catalogs, await readJSON(option('--file')), source, target, existing);
else throw new Error('Use export or import with --source, --target and --out. Import also needs --file.');
await writeFile(output, JSON.stringify(result, null, 2) + '\n', { flag: 'wx' });
console.log('Batch written locally. No store data was published.');
