"""Shared by the local CLI, FastAPI and Lambda. No AWS calls on import."""
import os
import random
import re
import time
from decimal import Decimal

QWEN = "qwen.qwen3-32b-v1:0"
MICRO = "amazon.nova-micro-v1:0"
LITE = "amazon.nova-lite-v1:0"
EMBED = "amazon.titan-embed-text-v2:0"
CHOICES = {"ap-south-1": (QWEN,), "us-east-1": (MICRO, LITE, QWEN)}
RATE_KEYS = ("PHASE_B_INPUT_USD_M", "PHASE_B_OUTPUT_USD_M", "PHASE_B_EMBED_USD_M")


def select(region, model):
    if model not in CHOICES.get(region, ()):
        raise ValueError("Unsupported region/model. Choose Mumbai Qwen3 or US East Nova Micro, Nova Lite or Qwen3.")
    return region, model


REGION, MODEL = select(os.getenv("PHASE_B_REGION", "ap-south-1"), os.getenv("PHASE_B_MODEL", QWEN))


def estimate(counts, env=None):
    env = os.environ if env is None else env
    if any(not env.get(k) for k in RATE_KEYS) or None in counts:
        return None
    rates = [Decimal(env[k]) for k in RATE_KEYS]
    if any(not r.is_finite() or r < 0 for r in rates):
        raise ValueError("Expected nonnegative USD rates per million tokens")
    return format(sum(n*r for n,r in zip(counts,rates,strict=True))/1000000, 'f')


def diagnostic(exc):
    response = getattr(exc, 'response', {})
    error = response.get('Error', {})
    meta = response.get('ResponseMetadata', {})
    code = str(error.get('Code', type(exc).__name__))
    message = str(error.get('Message', '')).lower()
    hint = {
        'AccessDeniedException': 'Check account authorization, role and model permissions.',
        'ValidationException': 'Check model ID, inference type and request parameters.',
        'ThrottlingException': 'Check regional invocation quotas and wait.',
        'ExpiredTokenException': 'Refresh your AWS login.',
        'MissingDependencyException': 'Install requirements-phase-b.txt including boto3[crt].'
    }.get(code, 'Inspect local configuration and AWS request ID.')
    if 'being verified' in message:
        hint = 'Account verification pending. Contact AWS Customer Service. Do not retry automatically.'
    elif 'operation not allowed' in message:
        hint = 'Operation not allowed. Check account eligibility, region and quotas with AWS Support.'
    rid = str(meta.get('RequestId',''))
    return dict(error=code if re.fullmatch(r'[\w.-]{1,80}',code) else 'provider_error',
                request_id=rid if re.fullmatch('[a-zA-Z0-9-]{1,128}',rid) else '',
                http_status=meta.get('HTTPStatusCode'), hint=hint, region=REGION)


def request(method, **args):
    # Only retry explicit throttling and temporary service responses.
    for attempt in range(3):
        try:
            return method(**args)
        except Exception as exc:
            info = diagnostic(exc)
            transient = info['error'] in {'ThrottlingException','ServiceUnavailableException','InternalServerException'}
            if not transient or attempt == 2:
                raise
            time.sleep(random.uniform(0, 0.5 * 2**attempt))
