"""Build deterministic ARM64 Lambda sources with the Standard storage package."""
import argparse
import pathlib
import zipfile


def package(destination, dependencies=None):
    folder = pathlib.Path(__file__).parent
    module = folder.parents[1]
    backend = next(parent for parent in folder.parents if parent.name == 'backend')
    sources = {'handler.py': folder / 'handler.py'}
    for name, source_folder in {
        'delivery_methods_api': module / 'delivery_methods_api',
        'tenant_security': backend / 'shared/tenant-security/tenant_security',
        'standard_serverless': backend / 'shared/standard-serverless/standard_serverless',
    }.items():
        for source in sorted(source_folder.rglob('*')):
            if source.is_file() and source.suffix in ('.py', '.pem') and '__pycache__' not in source.parts:
                sources[f'{name}/{source.relative_to(source_folder).as_posix()}'] = source
    if dependencies:
        for source in sorted(dependencies.rglob('*')):
            if source.is_file() and '__pycache__' not in source.parts:
                name = source.relative_to(dependencies).as_posix()
                if name in sources:
                    raise ValueError('Dependency collides with owned source: ' + name)
                sources[name] = source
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
    args = parser.parse_args()
    package(args.destination, args.dependencies)
