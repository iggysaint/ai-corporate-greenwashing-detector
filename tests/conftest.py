"""Shared test configuration: the suite runs offline and without rate limits."""

import os

os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["APP_ENV"] = "development"
