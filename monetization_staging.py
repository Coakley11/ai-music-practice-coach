"""Render staging entry point wrapping the existing billing ASGI application."""
import os
from monetization_staging_config import validate_staging_environment

validate_staging_environment(os.environ)

from monetization_service import app as billing_app  # noqa: E402
from music_billing_staging_middleware import StagingBoundary  # noqa: E402

app = StagingBoundary(billing_app)
