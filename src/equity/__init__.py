"""Bound library worker pools before backend numerical modules initialize."""

import os

for _variable in (
    "POLARS_MAX_THREADS",
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
):
    os.environ[_variable] = "1" if os.environ.get(_variable) == "1" else "2"
del _variable
