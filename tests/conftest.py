import shutil
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).parent.parent / "docs" / "exemples"


@pytest.fixture
def examples(tmp_path):
    """A writable copy of the example journals."""
    for path in EXAMPLES.glob("*.csv"):
        shutil.copy(path, tmp_path)
    return tmp_path
