"""Evidrant: exact, checked explanations of why a business number changed."""
import os

# Our calculations are small. Extra maths threads only fight each other, above all on small servers.
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
