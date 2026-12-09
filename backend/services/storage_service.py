import logging
from typing import Optional

import boto3
from botocore.config import Config

from utils import aws_config

logger = logging.getLogger(__name__)

class StorageService:
    def __init__(self):
        self.s3_client = boto3.client(
            "s3",
            region_name=aws_config.AWS_REGION,
            config=Config(signature_version="s3v4")
        )
        self.bucket_name = aws_config.S3_BUCKET

    def generate_upload_url(
        self,
        key: str,
        content_type: str,
        expiration: int = 900
    ) -> str:
        return self.s3_client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": key,
                "ContentType": content_type
            },
            ExpiresIn=expiration
        )

    def generate_download_url(
        self,
        key: str,
        expiration: int = 900
    ) -> str:
        return self.s3_client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": self.bucket_name,
                "Key": key
            },
            ExpiresIn=expiration
        )

    def get_object_metadata(self, key: str) -> dict:

        response = self.s3_client.head_object(
            Bucket=self.bucket_name,
            Key=key
        )

        return {
            "size_bytes": response.get("ContentLength", 0),
            "content_type": response.get("ContentType")
        }

    def get_object_bytes(self, key: str) -> bytes:
        """Đọc toàn bộ nội dung một object trên S3."""
        response = self.s3_client.get_object(
            Bucket=self.bucket_name,
            Key=key
        )
        return response["Body"].read()

    def put_object_bytes(self, key: str, data: bytes, content_type: str) -> None:
        """Ghi một object lên S3 (dùng để lưu bản dịch vào output/)."""
        self.s3_client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type
        )

    def find_translated_file(self, prefix: str) -> Optional[str]:

        paginator = self.s3_client.get_paginator("list_objects_v2")

        translated_files = []

        for page in paginator.paginate(
            Bucket=self.bucket_name,
            Prefix=prefix
        ):
            for obj in page.get("Contents", []):
                key = obj["Key"]

                if "/details/" in key:
                    continue

                if key.endswith("/"):
                    continue
                translated_files.append(obj)

        if not translated_files:
            return None

        latest_file = max(
            translated_files,
            key=lambda obj: obj["LastModified"]
        )

        return latest_file["Key"]