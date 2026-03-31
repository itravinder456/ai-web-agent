"""
AWS AssumeRole utility.

Role ARN and region are read from environment variables:
  AWS_ROLE_ARN = "arn:aws:iam::361809382565:role/ai-agent"
  AWS_REGION   = "ap-south-2"

Usage
─────
from app.aws.assume_role import assumed_role_client, assumed_role_session

# One client for a single service:
client = assumed_role_client("secretsmanager")
response = client.get_secret_value(SecretId="my-secret")

# Full session for multiple services (one STS call):
session = assumed_role_session()
s3      = session.client("s3")
dynamo  = session.client("dynamodb")
"""

import logging
import os
import uuid

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

load_dotenv()

# ── Config resolved once at import time ──────────────────────────────────────
_ROLE_ARN = os.getenv("AWS_ROLE_ARN")
_REGION   = os.getenv("AWS_REGION", "ap-south-2")
_DEFAULT_DURATION = 900   # 15 min — minimum AWS allows


def _require_role_arn() -> str:
    if not _ROLE_ARN:
        raise RuntimeError(
            "AWS_ROLE_ARN is not set. "
            "Add it to your .env file or environment."
        )
    return _ROLE_ARN


def assume_role(*, session_name: str | None = None, duration_seconds: int = _DEFAULT_DURATION) -> dict:
    """Call STS AssumeRole and return the raw Credentials dict.

    Keys returned: AccessKeyId, SecretAccessKey, SessionToken, Expiration.

    Args:
        session_name:     Optional human-readable session label.
                          Defaults to "ai-web-agent-<random-8-chars>".
        duration_seconds: Credential lifetime in seconds (900–43200). Default 900.

    Raises:
        RuntimeError: If AWS_ROLE_ARN is not set or STS rejects the request.
    """
    role_arn = _require_role_arn()
    name = session_name or f"ai-web-agent-{uuid.uuid4().hex[:8]}"

    try:
        sts = boto3.client("sts", region_name=_REGION)
        logger.info("Assuming IAM role %s (session: %s)", role_arn, name)
        response = sts.assume_role(
            RoleArn=role_arn,
            RoleSessionName=name,
            DurationSeconds=duration_seconds,
        )
        logger.info("Successfully assumed role %s", role_arn)
        return response["Credentials"]
    except ClientError as e:
        code = e.response["Error"]["Code"]
        raise RuntimeError(
            f"STS AssumeRole failed for '{role_arn}' ({code}): {e}"
        ) from e


def assumed_role_session(*, session_name: str | None = None, duration_seconds: int = _DEFAULT_DURATION) -> boto3.Session:
    """Return a boto3 Session backed by temporary role credentials.

    Use this when you need multiple AWS clients under the same assumed role.

    Example::

        session = assumed_role_session()
        s3     = session.client("s3")
        dynamo = session.client("dynamodb")
    """
    creds = assume_role(session_name=session_name, duration_seconds=duration_seconds)
    return boto3.Session(
        aws_access_key_id=creds["AccessKeyId"],
        aws_secret_access_key=creds["SecretAccessKey"],
        aws_session_token=creds["SessionToken"],
        region_name=_REGION,
    )


def assumed_role_client(service_name: str, *, session_name: str | None = None, duration_seconds: int = _DEFAULT_DURATION):
    """Return a boto3 client for *service_name* using temporary role credentials.

    Convenience wrapper around assumed_role_session for single-service use.

    Example::

        client = assumed_role_client("secretsmanager")
        secret = client.get_secret_value(SecretId="my-secret")
    """
    session = assumed_role_session(session_name=session_name, duration_seconds=duration_seconds)
    return session.client(service_name)
