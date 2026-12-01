"""Deterministic recognition worker package, using the AWS runtime boto3 only."""
import argparse
import ast
import hashlib
from pathlib import Path
import zipfile

def main():
    parser=argparse.ArgumentParser();parser.add_argument('output',type=Path);args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    source=root/'backend/modules/2.2-finance/2.2.1-administration/2.2.1.2-gestion-compras/2.2.1.2.4-facturas-proveedores/lambdas/mastererp-dev-adm-facturas-ia/handler.py'
    data=source.read_bytes().replace(b'\r\n',b'\n');ast.parse(data)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(args.output,'w') as archive:
        info=zipfile.ZipInfo('handler.py',(2020,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=0o100644<<16
        archive.writestr(info,data)
    print('worker_sha256='+hashlib.sha256(args.output.read_bytes()).hexdigest())

if __name__=='__main__':main()
