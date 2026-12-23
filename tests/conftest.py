"""Tests use demo mode and a temporary folder, so they never cost money or touch real data."""
import os
import tempfile

os.environ.update(ANTHROPIC_API_KEY="", GROQ_API_KEY="", DATABASE_URL="", LOGFIRE_TOKEN="", DEMO_DELAY="0",
                  DATA_DIR=tempfile.mkdtemp(prefix="ai-team-test-"))
