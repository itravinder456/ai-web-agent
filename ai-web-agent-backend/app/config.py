"""
Config loader — resolves secrets from AWS Secrets Manager or .env file.

Key rules
─────────
  GROQ_SECRET_KEY  → AWS Secrets Manager ONLY. Never read from .env.
                  Startup fails if AWS_SECRET_NAME is not configured.

  GROQ_MODEL    → .env / environment ONLY. Never overwritten by AWS.

  Everything else follows standard priority:
    1. AWS Secrets Manager  (when AWS_SECRET_NAME env var is set)
    2. .env / process environment variables

AWS setup (environment or ECS task definition):
  AWS_SECRET_NAME = "arn:aws:secretsmanager:ap-south-2:123456789012:secret:ai-web-agent/dev-qs00ki"
  AWS_ROLE_ARN    = "arn:aws:iam::123456789012:role/ai-agent"  # role to assume
  AWS_REGION      = "ap-south-2"      # defaults to ap-south-2

  If AWS_ROLE_ARN is set, the loader calls STS AssumeRole first and uses
  the temporary credentials to access Secrets Manager. This is the
  recommended pattern for cross-account access or least-privilege setups.

AWS secret must be a JSON object, e.g.:
  {
    "GROQ_SECRET_KEY": "gsk_..."
  }

.env file (local dev):
  AWS_SECRET_NAME=arn:aws:secretsmanager:ap-south-2:123456789012:secret:ai-web-agent/dev-qs00ki
  AWS_ROLE_ARN=arn:aws:iam::123456789012:role/ai-agent
  AWS_REGION=ap-south-2
  GROQ_MODEL=llama-3.1-8b-instant
"""

import json
import os
import logging

from dotenv import load_dotenv
from app.aws.assume_role import assumed_role_client

logger = logging.getLogger(__name__)

# ── Always load .env first ────────────────────────────────────────────────────
load_dotenv()

# Keys that MUST come from AWS — never accepted from .env / environment.
# If AWS_SECRET_NAME is not set, startup will raise immediately.
AWS_ONLY_KEYS: frozenset[str] = frozenset({
    "GROQ_SECRET_KEY",
})

# Keys that ALWAYS come from .env / environment — never overwritten by AWS.
ENV_ONLY_KEYS: frozenset[str] = frozenset({
    "GROQ_MODEL",
})


def _load_from_aws(secret_name: str) -> dict:
    """Fetch a JSON secret from AWS Secrets Manager.

    On ECS the task already IS the IAM role (injected via task role metadata),
    so AssumeRole is skipped and boto3 default credentials are used directly.
    AssumeRole is only used for local dev where AWS_ROLE_ARN is set.
    """
    import boto3
    from botocore.exceptions import ClientError

    role_arn = os.getenv("AWS_ROLE_ARN")
    if role_arn:
        # Local dev: assume the role explicitly
        client = assumed_role_client("secretsmanager")
    else:
        # ECS: task role credentials are injected automatically
        client = boto3.client("secretsmanager", region_name=os.getenv("AWS_REGION", "ap-south-2"))

    try:
        response = client.get_secret_value(SecretId=secret_name)
    except ClientError as e:
        code = e.response["Error"]["Code"]
        raise RuntimeError(
            f"Could not retrieve AWS secret '{secret_name}' ({code}): {e}"
        ) from e

    raw = response.get("SecretString") or ""
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(
            f"AWS secret '{secret_name}' is not valid JSON: {e}"
        ) from e


def _scrub_aws_only_keys() -> None:
    """Remove AWS_ONLY_KEYS from os.environ so .env values can never leak
    in place of the AWS-sourced secret."""
    for key in AWS_ONLY_KEYS:
        if key in os.environ:
            logger.warning(
                "Removing '%s' from environment — this key must come from "
                "AWS Secrets Manager, not from .env or the process environment.",
                key,
            )
            del os.environ[key]


def _inject_secrets(secrets: dict) -> None:
    """Write AWS secret values into os.environ, skipping ENV_ONLY_KEYS."""
    for key, value in secrets.items():
        if key in ENV_ONLY_KEYS:
            logger.debug("Skipping AWS injection for ENV_ONLY key: %s", key)
            continue
        os.environ[key] = str(value)   # overwrite — AWS is the authority


def load_config() -> None:
    """
    Call once at app startup (before any service is initialised).

    Local dev (``LOCAL_DEV=true``):
        Skips AWS entirely. All required keys must be present in the process
        environment or .env file — including ``GROQ_SECRET_KEY``.

    Production / staging:
        ``AWS_SECRET_NAME`` must be set. ``GROQ_SECRET_KEY`` is fetched from
        Secrets Manager and is never accepted from .env.

    Raises RuntimeError if secrets are unavailable.
    """
    if os.getenv("LOCAL_DEV", "false").lower() in ("true", "1", "yes"):
        logger.info("LOCAL_DEV mode: reading all secrets from environment / .env file.")
        missing = [k for k in AWS_ONLY_KEYS if not os.getenv(k)]
        if missing:
            raise RuntimeError(
                f"LOCAL_DEV is enabled but the following keys are missing from your "
                f".env file: {sorted(missing)}. "
                "Copy .env.example to .env and fill in the values."
            )
        return

    secret_name = os.getenv("AWS_SECRET_NAME")

    if not secret_name:
        _scrub_aws_only_keys()
        raise RuntimeError(
            "AWS_SECRET_NAME is not set. "
            f"The following keys require AWS Secrets Manager: {sorted(AWS_ONLY_KEYS)}. "
            "Set AWS_SECRET_NAME in your .env or environment to continue."
        )

    region = os.getenv("AWS_REGION", "ap-south-2")
    logger.info(
        "Loading secrets from AWS Secrets Manager: '%s' (region: %s, role: %s)",
        secret_name,
        region,
        os.getenv("AWS_ROLE_ARN") or "none — using default credentials",
    )

    # Scrub before fetching so there is no window where local values are used
    _scrub_aws_only_keys()

    secrets = _load_from_aws(secret_name)

    # Validate that AWS actually returned the required keys
    missing = AWS_ONLY_KEYS - secrets.keys()
    if missing:
        raise RuntimeError(
            f"AWS secret '{secret_name}' is missing required keys: {sorted(missing)}"
        )

    _inject_secrets(secrets)
    logger.info("AWS secrets loaded successfully.")


# ── Typed accessor ────────────────────────────────────────────────────────────

def get(key: str, default: str | None = None) -> str:
    """Return a config value; raise if required and missing."""
    value = os.getenv(key, default)
    if value is None:
        raise RuntimeError(
            f"Required config key '{key}' is not set. "
            "Add it to your AWS secret or (for non-sensitive keys) .env file."
        )
    return value


