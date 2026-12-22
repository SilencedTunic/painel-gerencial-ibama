import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from coletores import comum  # noqa: E402

comum.PAUSA_ENTRE_CHAMADAS = 0
