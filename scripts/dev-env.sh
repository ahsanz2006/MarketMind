# Source from the repository root: source scripts/dev-env.sh
# Local Mac fallback when Homebrew libomp is unavailable and the NLP extra is installed.
# The library comes from the lockfile-verified PyTorch package. No global binaries are changed.
_equity_omp_dir="$PWD/.venv/lib/python3.12/site-packages/torch/lib"
if [ "$(uname -s)" = "Darwin" ] && [ -f "$_equity_omp_dir/libomp.dylib" ]; then
  export DYLD_LIBRARY_PATH="$_equity_omp_dir${DYLD_LIBRARY_PATH:+:$DYLD_LIBRARY_PATH}"
fi
export POLARS_MAX_THREADS=2
export OMP_NUM_THREADS=2
export OPENBLAS_NUM_THREADS=2
unset _equity_omp_dir
