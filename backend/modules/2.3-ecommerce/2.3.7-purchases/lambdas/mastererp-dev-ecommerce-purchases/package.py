"""Build a deterministic Ecommerce purchases Lambda ZIP (pure Python: pg8000; boto3 comes with the runtime)."""
import argparse
import pathlib
import zipfile

SHARED_FILES = ("__init__.py", "identity_access.py", "foundation_access.py", "rds-us-west-1-bundle.pem")
DEPENDENCY_PREFIXES = ("pg8000", "scramp", "asn1crypto", "dateutil", "six.py")


def package(destination: pathlib.Path, dependencies: pathlib.Path | None = None) -> list[str]:
    folder = pathlib.Path(__file__).parent
    module = folder.parents[1]
    shared = next(parent for parent in folder.parents if parent.name == 'backend') / "shared/tenant-security/tenant_security"
    sources = {"handler.py": folder / "handler.py"}
    for source in sorted((module / "ecommerce_purchases_api").glob("*.py")):
        sources[f"ecommerce_purchases_api/{source.name}"] = source
    for name in SHARED_FILES:
        sources[f"tenant_security/{name}"] = shared / name
    if dependencies:
        for source in dependencies.rglob("*"):
            relative = source.relative_to(dependencies)
            if (source.is_file() and relative.parts[0].startswith(DEPENDENCY_PREFIXES)
                    and "__pycache__" not in relative.parts and source.suffix != ".pyc"):
                sources[relative.as_posix()] = source
    with zipfile.ZipFile(destination, "w") as archive:
        for name, source in sorted(sources.items()):
            entry = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, source.read_bytes().replace(b"\r\n", b"\n") if source.suffix == ".py" else source.read_bytes())
    return sorted(sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=pathlib.Path)
    parser.add_argument("--dependencies", type=pathlib.Path)
    args = parser.parse_args()
    names = package(args.destination, args.dependencies)
    print(f"{len(names)} files -> {args.destination}")
