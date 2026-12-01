"""Tests for the rutor command."""

import os as _os
import tempfile as _tempfile

# Tests never write into the person's own ~/.config/pixelbygget: the Cesium ion ledger and the
# remembered yes live there. A test that needs its own home sets PIXELBYGGET_HOME itself.
if not _os.environ.get("PIXELBYGGET_HOME"):
    _os.environ["PIXELBYGGET_HOME"] = _tempfile.mkdtemp(prefix="rutor-tests-")
