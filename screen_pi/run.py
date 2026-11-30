"""Entry point on the screen Pi: ``python3 -I /opt/mouflon-screen/run.py``.

Isolated mode (-I) ignores PYTHONPATH and the working directory, so the program's
own root-owned folder is added explicitly.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mouflon_screen.__main__ import main

sys.exit(main())
