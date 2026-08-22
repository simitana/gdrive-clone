from functools import lru_cache

import boto3
from botocore.client import Config

from app.config import get_settings

settings = get_settings()


def _endpoint_url(host: str) -> str:
    scheme = "https" if settings.minio_secure else "http"
    return f"{scheme}://{host}"


@lru_cache
def internal_client():
    return boto3.client(
        "s3",
        endpoint_url=_endpoint_url(settings.minio_endpoint),
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )


@lru_cache
def public_client():
    return boto3.client(
        "s3",
        endpoint_url=_endpoint_url(settings.minio_public_endpoint),
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
        region_name="us-east-1",
    )


def build_storage_key(owner_id, file_id) -> str:
    return f"users/{owner_id}/{file_id}"


def create_multipart_upload(key: str, content_type: str) -> str:
    response = internal_client().create_multipart_upload(
        Bucket=settings.minio_bucket, Key=key, ContentType=content_type
    )
    return response["UploadId"]


def presigned_part_url(key: str, upload_id: str, part_number: int, expires: int) -> str:
    return public_client().generate_presigned_url(
        "upload_part",
        Params={
            "Bucket": settings.minio_bucket,
            "Key": key,
            "UploadId": upload_id,
            "PartNumber": part_number,
        },
        ExpiresIn=expires,
    )


def presigned_put_url(key: str, content_type: str, expires: int) -> str:
    return public_client().generate_presigned_url(
        "put_object",
        Params={"Bucket": settings.minio_bucket, "Key": key, "ContentType": content_type},
        ExpiresIn=expires,
    )


def presigned_get_url(key: str, expires: int, filename: str | None = None) -> str:
    params = {"Bucket": settings.minio_bucket, "Key": key}
    if filename:
        params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
    return public_client().generate_presigned_url("get_object", Params=params, ExpiresIn=expires)


def complete_multipart_upload(key: str, upload_id: str, parts: list[dict]) -> None:
    internal_client().complete_multipart_upload(
        Bucket=settings.minio_bucket,
        Key=key,
        UploadId=upload_id,
        MultipartUpload={"Parts": parts},
    )


def abort_multipart_upload(key: str, upload_id: str) -> None:
    internal_client().abort_multipart_upload(
        Bucket=settings.minio_bucket, Key=key, UploadId=upload_id
    )


def head_object(key: str) -> dict:
    return internal_client().head_object(Bucket=settings.minio_bucket, Key=key)


def delete_object(key: str) -> None:
    internal_client().delete_object(Bucket=settings.minio_bucket, Key=key)
