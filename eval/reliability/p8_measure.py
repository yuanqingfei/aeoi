"""P8 paired release MCP measurements. Offline."""
from pathlib import Path
import sys
from p7_measure import frozen, measure
from p8_cases import DEST

DIGEST = "335397cc30c2b3e6dac6caa54bc17f5cfbf78d9ffb60577ba3b9c6544835af02"
LOCAL = Path("reports/p8-local.jsonl")


def panel():
    rows = frozen(DEST,DIGEST)
    if len(rows)!=1008:
        raise ValueError("Wrong panel")
    return rows


if __name__=="__main__":
    measure(Path(sys.argv[1]),panel(),81008)
