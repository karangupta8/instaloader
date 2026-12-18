"""Write a finished output file only once it is complete.

Encoders write to a temporary sibling named ".partial-<name>", renamed onto the final name only when
the whole write succeeded. A run killed mid-encode leaves just that temporary file: the already-downloaded
check ignores it, and the next run starts it again.
"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

PARTIAL_PREFIX = ".partial-"


def is_partial(name: str) -> bool:
    return name.startswith(PARTIAL_PREFIX)


@contextmanager
def partial_output(final: Path) -> Iterator[Path]:
    """Yield a temporary path to write to. On success it replaces `final`; on any failure it is removed."""
    temp = final.with_name(PARTIAL_PREFIX + final.name)
    temp.unlink(missing_ok=True)
    try:
        yield temp
        os.replace(temp, final)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
