"""Build a deterministic ZIP shared by the NEXUS connector and authority Lambdas."""
import argparse
import pathlib
import zipfile


def package(destination, dependencies=None):
    folder = pathlib.Path(__file__).parent
    module = folder.parents[1]
    backend = next(parent for parent in folder.parents if parent.name == 'backend')
    shared = backend / 'shared/tenant-security/tenant_security'
    sources = {'handler.py': folder / 'handler.py', 'authority_handler.py': folder / 'authority_handler.py'}
    for source in sorted((module / 'nexus_api').glob('*.py')):
        sources[f'nexus_api/{source.name}'] = source
    for name in ('__init__.py', 'auth.py', 'db.py', 'http.py', 'rds-us-west-1-bundle.pem'):
        sources[f'tenant_security/{name}'] = shared / name
    for source in sorted((backend / 'shared/standard-serverless/standard_serverless').glob('*.py')):
        sources[f'standard_serverless/{source.name}'] = source
    if dependencies:
        for source in dependencies.rglob('*'):
            if source.is_file() and '__pycache__' not in source.parts:
                sources[source.relative_to(dependencies).as_posix()] = source
    with zipfile.ZipFile(destination, 'w') as archive:
        for name, source in sorted(sources.items()):
            entry = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, source.read_bytes())


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=pathlib.Path)
    parser.add_argument('--dependencies', type=pathlib.Path)
    arguments = parser.parse_args()
    package(arguments.destination, arguments.dependencies)
