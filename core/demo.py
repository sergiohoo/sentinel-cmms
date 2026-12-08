"""Shared demo-data settings.

Every seed command (``seed_*_demo``) and the Playwright demo automation use
this single password. Override it with the ``DEMO_PASSWORD`` environment
variable; the fallback is intended for local development only and must never
be used on a reachable deployment.
"""
import os

DEMO_PASSWORD = os.environ.get('DEMO_PASSWORD', 'DemoLocal2026!')
