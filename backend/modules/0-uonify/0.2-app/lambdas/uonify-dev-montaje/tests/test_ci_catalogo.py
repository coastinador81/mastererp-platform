"""Pruebas de lo que añade I1a al job imagen y de los scripts que salen del workflow (F2), sin docker, red ni AWS.

ci/catalogo.sh pide a la imagen, sin red, la lista de comandos de FilmCraft (filmcraft-cli commands --json), los
formatos y los presets de exportación, file.exportMedia y export.queue.add (describe) y las herramientas MCP
(tools/list); ci/catalogo.py lo resume: si hay un comando propio de unión de clips o de copia sin recodificar. Es un
dato: sale con 0 aunque docker falle. ci/binario.sh, ci/inventario.sh y medida/keepalive.sh hacen lo mismo que el
run de su paso, que salió del workflow para que no pase de 480 líneas.
"""
import json
import pathlib
import re

from test_ci import AQUI, CI, FLUJO, Base, falso

COMANDOS = [{'id': 'file.exportMedia', 'label': 'Export Media', 'params': '{"path":str,"format":str}'},
            {'id': 'export.formats', 'label': 'List Export Formats', 'params': '{}'},
            {'id': 'sequence.nestSequences', 'label': 'Insert sequences as nests', 'params': '{"on":bool?}'},
            {'id': 'edit.copy', 'label': 'Copy', 'params': '{}'}]
FORMATOS = [{'id': 'h264', 'label': 'H.264', 'extension': 'mp4', 'video': True, 'audio': True, 'available': True},
            {'id': 'apv', 'label': 'APV', 'extension': 'mp4', 'video': True, 'audio': True, 'available': False}]
PRESETS = [{'name': 'Match Source - Adaptive High Bitrate', 'category': 'Built-in', 'format': 'h264'}]
MCP = ('{"jsonrpc":"2.0","id":1,"result":{"serverInfo":{"name":"filmcraft","version":"0.9.0"}}}\n'
       '{"jsonrpc":"2.0","id":2,"result":{"tools":[{"name":"command_run"},{"name":"media_import"}]}}\n')


class Catalogo(Base):
    def docker(self, comandos=COMANDOS, falla=False):
        (self.sim / 'comandos.json').write_text(json.dumps(comandos), encoding='utf-8')
        (self.sim / 'formatos.json').write_text(json.dumps(FORMATOS), encoding='utf-8')
        (self.sim / 'presets.json').write_text(json.dumps(PRESETS), encoding='utf-8')
        (self.sim / 'mcp.json').write_text(MCP, encoding='utf-8')
        cuerpo = ('echo "fallo de docker" >&2; exit 125' if falla else
                  'case "$*" in\n  *" mcp") cat > "$SIM/mcp.stdin"; cat "$SIM/mcp.json" ;;\n'
                  '  *"commands --json") cat "$SIM/comandos.json" ;;\n  *"exec export.formats") cat "$SIM/formatos.json" ;;\n'
                  '  *"--list-presets") cat "$SIM/presets.json" ;;\n'
                  '  *"describe file.exportMedia") echo \'{"id":"file.exportMedia","params":"{\\"bitrateKbps\\":u32?}"}\' ;;\n'
                  '  *"describe export.queue.add") echo "unknown command" >&2; exit 1 ;;\n'
                  '  *) echo "no simulado" >&2; exit 125 ;;\nesac')
        falso(self.bin, 'docker', cuerpo)
        falso(self.bin, 'timeout', 'shift 3; exec "$@"')

    def test_catalogo_sh_con_docker_falso(self):
        self.docker()
        hecho = self.bash('catalogo.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        llamadas = [x for x in self.llamadas() if x.startswith('docker ')]
        self.assertEqual(len(llamadas), 6)
        for llamada in llamadas:
            for opcion in ('--network none', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges',
                           '--entrypoint /opt/filmcraft/bin/filmcraft-cli sha256:' + 'a' * 64):
                self.assertIn(opcion, llamada)
        entrada = (self.sim / 'mcp.stdin').read_text(encoding='utf-8').splitlines()
        self.assertEqual([json.loads(x).get('method') for x in entrada],
                         ['initialize', 'notifications/initialized', 'tools/list'])
        self.assertIn('- Comandos: 4 (código 0); de exportar: export.formats, file.exportMedia', hecho.stdout)
        self.assertIn('- ¿Unión propia de clips? ninguno. ¿Copia sin recodificar? ninguno', hecho.stdout)
        self.assertIn('- Formatos de exportación: h264, apv (no disponible)', hecho.stdout)
        self.assertIn('- Presets: 1: Match Source - Adaptive High Bitrate (h264)', hecho.stdout)
        self.assertIn('bitrateKbps', hecho.stdout)
        self.assertIn("- MCP: {'name': 'filmcraft', 'version': '0.9.0'}; herramientas: command_run, media_import",
                      hecho.stdout)
        resumen = json.loads((self.sim / 'ficha' / 'catalogo.json').read_text(encoding='utf-8'))
        self.assertEqual(resumen['colaExport'], {'error': 'unknown command'})

    def test_busca_union_y_copia_sin_recodificar(self):
        self.docker(COMANDOS + [{'id': 'timeline.concatenate', 'label': 'Join clips', 'params': '{}'},
                                {'id': 'export.smartRender', 'label': 'Smart render (no re-encode)', 'params': '{}'}])
        hecho = self.bash('catalogo.sh', 'sha256:' + 'b' * 64, str(self.sim / 'ficha'))
        self.assertIn('¿Unión propia de clips? timeline.concatenate. ¿Copia sin recodificar? export.smartRender',
                      hecho.stdout)

    def test_un_dato_que_no_frena_aunque_docker_falle(self):
        self.docker(falla=True)
        hecho = self.bash('catalogo.sh', 'sha256:' + 'c' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0)
        self.assertIn('- Comandos: 0 (código 125; fallo de docker)', hecho.stdout)
        self.assertEqual((self.sim / 'ficha' / 'mcp.codigo').read_text(encoding='ascii'), '125\n')
        self.assertEqual(self.bash('catalogo.sh').returncode, 2)

    def test_paso_del_workflow(self):
        flujo = FLUJO.read_text(encoding='utf-8')
        paso = [x for x in flujo.split('\n      - name: ') if 'bash "$MOTOR/ci/catalogo.sh"' in x]
        self.assertEqual(len(paso), 1)
        self.assertNotIn('continue-on-error', paso[0], 'sale con 0: no hace falta dejar pasar un fallo')
        self.assertIn("if: (success() || failure()) && steps.build.outcome == 'success'", paso[0])
        self.assertIn('bash "$MOTOR/ci/catalogo.sh" "$IMAGEN" "$RUNNER_TEMP/ficha/catalogo"', paso[0])


class Salidos(Base):
    """Los runs que salieron del workflow a ci/binario.sh, ci/inventario.sh y medida/keepalive.sh."""

    def test_binario_sh(self):
        falso(self.bin, 'docker', 'case "$1" in create) echo cid9 ;; cp) touch "$3" ;; rm) ;; *) exit 125 ;; esac')
        falso(self.bin, 'python3', 'exit 0')
        hecho = self.bash('binario.sh', 'sha256:' + 'a' * 64, str(self.sim / 'bin2'), str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        self.assertEqual(self.llamadas(), [
            f'docker create --network none sha256:{"a" * 64}',
            f'docker cp cid9:/opt/filmcraft/bin/filmcraft-cli {self.sim / "bin2" / "filmcraft-cli"}', 'docker rm cid9',
            f'python3 -I {CI / "binario.py"} {self.sim / "bin2" / "filmcraft-cli"} {self.sim / "ficha"}'])
        self.assertEqual(self.bash('binario.sh').returncode, 2)

    def test_inventario_sh(self):
        falso(self.bin, 'docker', 'case "$*" in *dpkg-query*) echo "libc6\t2.41" ;; *pip*) echo "pip==25.0" ;; '
                                  '*) exit 125 ;; esac')
        falso(self.bin, 'python3', 'exit 0')
        hecho = self.bash('inventario.sh', 'sha256:' + 'a' * 64, str(self.sim / 'ficha'))
        self.assertEqual(hecho.returncode, 0, hecho.stderr)
        llamadas = self.llamadas()
        self.assertEqual(len(llamadas), 3)
        for llamada in llamadas[:2]:
            self.assertTrue(llamada.startswith('docker run --rm --network none --read-only --tmpfs /tmp:'), llamada)
        self.assertEqual((self.sim / 'ficha' / 'pip.txt').read_text(encoding='utf-8'), 'pip==25.0\n')
        self.assertEqual(llamadas[2], f'python3 -I {CI / "comprobar_imagen.py"} inventario '
                                      f'{self.sim / "ficha" / "dpkg.txt"} {self.sim / "ficha" / "pip.txt"}')

    def test_keepalive_sh(self):
        falso(self.bin, 'sudo', 'exit 0')
        for valor, salida in (('60', 0), ('7200', 1)):
            with self.subTest(valor=valor):
                falso(self.bin, 'sysctl', f'echo {valor}')
                hecho = self.bash_medida('keepalive.sh')
                self.assertEqual(hecho.returncode, salida, hecho.stdout + hecho.stderr)
        self.assertIn('sudo sysctl -w net.ipv4.tcp_keepalive_time=60 net.ipv4.tcp_keepalive_intvl=30 '
                      'net.ipv4.tcp_keepalive_probes=5', self.llamadas())

    def bash_medida(self, script):
        import subprocess
        todo = {'PATH': f'{self.bin}:/bin:/usr/bin', 'SIM': str(self.sim), 'HOME': str(self.sim)}
        return subprocess.run(['bash', str(AQUI / 'medida' / script)], env=todo, capture_output=True, text=True,
                              timeout=60)

    def test_los_pasos_llaman_a_los_scripts(self):
        flujo = FLUJO.read_text(encoding='utf-8')
        for linea in ('run: bash "$MOTOR/ci/binario.sh" "$IMAGEN" "$RUNNER_TEMP/binario" "$RUNNER_TEMP/ficha/binario" '
                      '>> "$GITHUB_STEP_SUMMARY"',
                      'run: bash "$MOTOR/ci/inventario.sh" "$IMAGEN" "$RUNNER_TEMP/ficha" >> "$GITHUB_STEP_SUMMARY"',
                      'run: bash "$MOTOR/medida/keepalive.sh"'):
            self.assertIn(linea, flujo)
        codigo = '\n'.join(x for x in flujo.split('\n') if not x.lstrip().startswith('#'))
        self.assertFalse(re.search(r'sysctl|docker cp|dpkg-query', codigo), 'la lógica vive en los scripts')
        self.assertTrue(pathlib.Path(AQUI / 'medida' / 'keepalive.sh').is_file())


if __name__ == '__main__':
    import unittest
    unittest.main()
