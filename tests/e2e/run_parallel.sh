#!/usr/bin/env bash
# Run scenario groups in parallel against the running app (4 Chrome instances at a time).
# usage: bash tests/e2e/run_parallel.sh <run-name> [prefixes...]
run=${1:-par}; shift
prefixes=${@:-a_ b_ c_ d_ e_ f_ g_ h_ i_ j_ k_auto_e k_auto_h}
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
mkdir -p eval/e2e
n=0
for p in $prefixes; do
  python tests/e2e/run_all.py --only "$p" --run "${run}_${p}" --no-bench > "eval/e2e/${run}_${p}.log" 2>&1 &
  n=$((n+1)); sleep 2
  if [ $((n % 4)) -eq 0 ]; then wait; fi
done
wait
grep -h -E "^\s+->" eval/e2e/${run}_*.log | sed 's/^ *//'
