"""File storage for approved client files. Uses S3-compatible object storage when S3_BUCKET is set,
otherwise the local DATA_DIR folder."""
import shutil

from . import config as C


def s3_enabled():
    return bool(C.S3_BUCKET)


def _client():
    import boto3
    return boto3.client(
        "s3",
        endpoint_url=C.S3_ENDPOINT or None,
        aws_access_key_id=C.S3_ACCESS_KEY or None,
        aws_secret_access_key=C.S3_SECRET_KEY or None,
        region_name=C.S3_REGION or "auto",
    )


def _local(prefix):
    base = (C.DATA_DIR / prefix).resolve()
    root = C.DATA_DIR.resolve()
    if root != base and root not in base.parents:
        raise ValueError("Invalid storage path.")
    return base


def write_text(prefix, rel, text):
    if s3_enabled():
        _client().put_object(Bucket=C.S3_BUCKET, Key=f"{prefix}/{rel}",
                             Body=text.encode("utf-8"), ContentType="text/plain; charset=utf-8")
        return
    base = _local(prefix)
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        raise ValueError("Invalid file name.")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def list_files(prefix):
    """Return [(relative_path, bytes)] under a prefix."""
    if s3_enabled():
        cl, out, token = _client(), [], None
        start = prefix.rstrip("/") + "/"
        while True:
            kw = {"Bucket": C.S3_BUCKET, "Prefix": start}
            if token:
                kw["ContinuationToken"] = token
            r = cl.list_objects_v2(**kw)
            for o in r.get("Contents", []):
                key = o["Key"]
                if key.endswith("/"):
                    continue
                body = cl.get_object(Bucket=C.S3_BUCKET, Key=key)["Body"].read()
                out.append((key[len(start):], body))
            if not r.get("IsTruncated"):
                break
            token = r.get("NextContinuationToken")
        return out
    base = _local(prefix)
    if not base.exists():
        return []
    return [(p.relative_to(base).as_posix(), p.read_bytes()) for p in sorted(base.rglob("*")) if p.is_file()]


def read_bytes(prefix, rel):
    for name, data in list_files(prefix):
        if name == rel:
            return data
    return None


def delete_prefix(prefix):
    if s3_enabled():
        cl = _client()
        start = prefix.rstrip("/") + "/"
        token = None
        while True:
            kw = {"Bucket": C.S3_BUCKET, "Prefix": start}
            if token:
                kw["ContinuationToken"] = token
            r = cl.list_objects_v2(**kw)
            keys = [{"Key": o["Key"]} for o in r.get("Contents", [])]
            if keys:
                cl.delete_objects(Bucket=C.S3_BUCKET, Delete={"Objects": keys})
            if not r.get("IsTruncated"):
                break
            token = r.get("NextContinuationToken")
        return
    base = _local(prefix)
    if base.exists():
        shutil.rmtree(base, ignore_errors=True)
