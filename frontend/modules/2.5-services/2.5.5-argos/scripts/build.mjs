import { cp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, resolve } from 'node:path';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const output = resolve(root, 'dist');

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });
const html = (await readFile(resolve(root, 'index.html'), 'utf8'))
  .replace('../../../shared/ui/design-tokens.css', './shared/ui/design-tokens.css');
await writeFile(resolve(output, 'index.html'), html);
await cp(resolve(root, 'src'), resolve(output, 'src'), { recursive: true });
await mkdir(resolve(output, 'shared/ui'), { recursive: true });
await cp(resolve(root, '../../../shared/ui/design-tokens.css'), resolve(output, 'shared/ui/design-tokens.css'));
console.log(`Argos frontend packaged in ${output}`);
