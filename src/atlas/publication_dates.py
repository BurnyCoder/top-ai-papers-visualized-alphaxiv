"""Export first-publication days in the exact row order of the full paper map."""
from datetime import date
from functools import lru_cache
import gzip
import hashlib
import io

import numpy as np
import pyarrow.parquet as pq

from .io import save_bytes


@lru_cache(maxsize=32768)
def _day_code(value):
    """Encode an ISO calendar date as YYYYMMDD, reserving zero for unknown dates."""
    if not value:
        return 0
    try:
        day = date.fromisoformat(value)
    except ValueError:
        return 0
    return int(value.replace("-", "")) if day.isoformat() == value else 0


def write_date_index(target, paper_table, catalog, snapshot):
    """Bind the date column to the published map before exposing it to the viewer."""
    table = pq.ParquetFile(paper_table)
    count = table.metadata.num_rows
    if snapshot != catalog["snapshot"] or count != catalog["count"]:
        raise ValueError("The publication dates and map describe different catalogs")
    days = np.empty(count, dtype="<u4")
    order = hashlib.sha256()
    start = 0
    # Read only these two columns, in file order. https://arrow.apache.org/docs/python/generated/pyarrow.parquet.ParquetFile.html
    for batch in table.iter_batches(columns=["id", "date"]):
        ids, dates = batch.columns
        order.update(("\n".join(ids.to_pylist()) + "\n").encode())
        stop = start + batch.num_rows
        days[start:stop] = [_day_code(value) for value in dates.to_pylist()]
        start = stop
    if start != count or order.hexdigest() != catalog["ordered_group_sha256"]:
        raise ValueError("The publication dates do not follow the map's paper order")

    checksum = hashlib.sha256(days).hexdigest()
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb", compresslevel=5, mtime=0) as stream:
        stream.write(days)
    path = target / "publication-days.bin.gz"
    save_bytes(path, packed.getvalue())
    return dict(url=f"{path.name}?v={checksum[:12]}", count=count,
                ordered_group_sha256=order.hexdigest(), sha256=checksum)
