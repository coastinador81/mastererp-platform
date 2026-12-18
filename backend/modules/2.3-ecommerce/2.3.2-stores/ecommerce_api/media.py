import os
from pathlib import Path
from uuid import uuid4

import boto3

ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_BYTES = 2 * 1024 * 1024


class StoreMedia:
    def __init__(self, tenant_id: str):
        self.tenant_id = tenant_id
        self.bucket = os.environ["STOREFRONT_MEDIA_BUCKET"]
        self.public_base = os.environ["STOREFRONT_MEDIA_PUBLIC_BASE"].rstrip("/")
        self.s3 = boto3.client("s3")

    def logo_upload_request(self, company_id: str, store_id: str, payload: dict) -> dict:
        purpose = payload.get('purpose', 'logo')
        if purpose not in ('logo', 'favicon'):
            raise ValueError('Invalid media purpose')
        content_type, size = payload.get("content_type"), payload.get("size")
        if content_type not in (ALLOWED_TYPES if purpose == 'logo' else {'image/png', 'image/webp'}) or not isinstance(size, int) or not 1 <= size <= MAX_BYTES:
            raise ValueError("Invalid logo")
        logo_id = str(uuid4())
        key = f"storefront-media/{self.tenant_id}/{company_id}/{store_id}/{purpose}/{logo_id}{ALLOWED_TYPES[content_type]}"
        upload = self.s3.generate_presigned_post(
            Bucket=self.bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[{"Content-Type": content_type}, ["content-length-range", 1, MAX_BYTES]],
            ExpiresIn=300,
        )
        return {
            "id": logo_id,
            "name": Path(str(payload.get("filename") or "logo")).name[:200],
            "key": key,
            "url": f"{self.public_base}/{key}",
            "content_type": content_type,
            "upload": upload,
        }
