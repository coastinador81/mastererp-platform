import { spawnSync } from 'node:child_process';

const root = new URL('..', import.meta.url);
const run = args => spawnSync('npm', args, {
  cwd: root,
  env: process.env,
  stdio: 'inherit',
  shell: process.platform === 'win32',
});

const build = run(['run', 'build:local']);
if (build.error) throw build.error;
if (build.status) process.exit(build.status);

const preview = run(['run', 'preview:local']);
if (preview.error) throw preview.error;
process.exit(preview.status ?? 1);
