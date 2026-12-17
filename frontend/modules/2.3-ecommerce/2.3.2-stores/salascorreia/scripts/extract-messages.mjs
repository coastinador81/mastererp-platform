/** One-time migration of existing bilingual calls. No network, credentials or runtime data. */
import ts from 'typescript';
import { createHash } from 'node:crypto';
import { readdir, readFile, writeFile, mkdir } from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const output = path.resolve(root, 'src/vendor/commerce/messages');
const write = process.argv.includes('--write');
const catalogs = { 'es-ES': {}, 'pt-PT': {} };
try {
  for (const locale of Object.keys(catalogs)) {
    catalogs[locale] = JSON.parse(await readFile(path.join(output, `${locale}.json`), 'utf8'));
  }
} catch (error) { if (error.code !== 'ENOENT') throw error; }

async function walk(directory) {
  for (const entry of await readdir(directory, { withFileTypes: true })) {
    const filename = path.join(directory, entry.name);
    if (entry.isDirectory()) { await walk(filename); continue; }
    if (!/\.tsx?$/.test(entry.name) || /\.test\./.test(entry.name)) continue;
    const text = await readFile(filename, 'utf8');
    const source = ts.createSourceFile(filename, text, ts.ScriptTarget.Latest, true);
    const bindings = new Set();
    for (const statement of source.statements) {
      if (!ts.isImportDeclaration(statement) || !statement.moduleSpecifier.text.endsWith('storefront-copy')) continue;
      for (const binding of statement.importClause?.namedBindings?.elements || []) {
        if ((binding.propertyName?.text || binding.name.text) === 'storeCopy') bindings.add(binding.name.text);
      }
    }
    if (!bindings.size) continue;
    const edits = [];
    function visit(node) {
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && bindings.has(node.expression.text)
          && node.arguments.length >= 2 && node.arguments.slice(0, 2).every(ts.isStringLiteralLike)) {
        const [portuguese, spanish] = node.arguments.slice(0, 2).map(argument => argument.text);
        const context = path.relative(root, filename).replaceAll(path.sep, '/');
        const id = `storefront.${createHash('sha256').update(`${context}\0${spanish}\0${portuguese}`).digest('hex').slice(0, 20)}`;
        if (Object.hasOwn(catalogs['es-ES'], id) && catalogs['es-ES'][id] !== spanish) throw new Error('Message ID collision');
        catalogs['es-ES'][id] = spanish;
        catalogs['pt-PT'][id] = portuguese;
        edits.push([node.arguments[0].getStart(source), node.arguments[1].end, JSON.stringify(id)]);
      }
      ts.forEachChild(node, visit);
    }
    visit(source);
    if (write && edits.length) {
      let updated = text;
      for (const [start, end, replacement] of edits.sort((a, b) => b[0] - a[0])) updated = updated.slice(0, start) + replacement + updated.slice(end);
      await writeFile(filename, updated);
    }
  }
}
await walk(path.join(root, 'app'));
await walk(path.join(root, 'src'));
if (write) {
  await mkdir(output, { recursive: true });
  for (const [locale, messages] of Object.entries(catalogs)) {
    await writeFile(path.join(output, `${locale}.json`), JSON.stringify(Object.fromEntries(Object.entries(messages).sort()), null, 2) + '\n');
  }
}
console.log(`${Object.keys(catalogs['es-ES']).length} messages; ${write ? 'migration written' : 'read only, use --write to migrate'}`);
