import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "powerbi"))  # gerador e validar, qualquer que seja a ordem dos testes
sys.path.insert(0, str(RAIZ))

from coletores import comum  # noqa: E402

comum.PAUSA_ENTRE_CHAMADAS = 0
