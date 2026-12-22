#!/bin/bash
# Scores of JPlag 6.2.0 and Dolos (library 3.6.0) for Experiments 7 and 11.
#   python tools/export_inputs.py WORKDIR && tools/run_tools.sh WORKDIR
# Needs Java 21, Maven and Node.js 18 or newer.  JPlag uses its default minimum match length per language.
set -e
W=$(realpath "$1"); H=$(dirname "$(realpath "$0")")
(cd "$H/jplag" && [ -d out ] || (cd "$H/jplag" && mvn -q dependency:copy-dependencies -DoutputDirectory=lib && mkdir -p out && javac -cp "lib/*" -d out src/main/java/Driver.java))
[ -d "$H/dolos/node_modules" ] || (cd "$H/dolos" && npm install --silent)
jplag() { java -Xmx5g -cp "$H/jplag/lib/*:$H/jplag/out" Driver "$@"; }      # language new old out merging normalize
Q=$W/codeq; mkdir -p "$W/jplag_out" "$W/dolos_out"
ATTACKS="T0_exact T1a_comments T1b_relayout T2a_rename T2b_rename_literals T3a_insert T3b_delete T3c_reorder T3d_heavy P_partial40 P_partial15 P_padding"
if [ -d "$Q" ]; then
  for m in 0 1; do
    for t in $ATTACKS; do [ -s "$W/jplag_out/${t}_m$m.csv" ] || jplag python "$Q/$t" "$Q/reg" "$W/jplag_out/${t}_m$m.csv" $m 0; done
    for b in $(seq 0 9); do [ -s "$W/jplag_out/neg${b}_m$m.csv" ] || jplag python "$Q/neg_b/$b/neg" "$Q/reg" "$W/jplag_out/neg${b}_m$m.csv" $m 0; done
  done
  [ -s "$W/dolos_out/attacks.csv" ] || node "$H/dolos/driver.mjs" python "$Q/reg" "$W/dolos_out/attacks.csv" $(for t in $ATTACKS; do echo "$Q/$t"; done)
  if [ ! -s "$W/dolos_out/neg.csv" ]; then
    for b in $(seq 0 9); do ln -sfn "$Q/neg_b/$b/neg" "$Q/negb$b"; done
    node "$H/dolos/driver.mjs" python "$Q/reg" "$W/dolos_out/neg.csv" $(for b in $(seq 0 9); do echo "$Q/negb$b"; done)
  fi
fi
for c in "$W"/irplag/case-*; do
  [ -d "$c" ] || continue
  for m in 0 1; do for n in 0 1; do [ -s "$c/jplag_m${m}_n$n.csv" ] || jplag java "$c/new" "$c/old" "$c/jplag_m${m}_n$n.csv" $m $n; done; done
  [ -s "$c/dolos.csv" ] || node "$H/dolos/driver.mjs" java "$c/old" "$c/dolos.csv" "$c/new"
done
for d in "$W"/llm_tools/*/; do
  [ -d "$d" ] || continue
  n=$(basename "$d")
  jplag python "$W/llm_tools/$n" "$Q/reg" "$W/llm_tools/${n}_jplag.csv" 0 0
  node "$H/dolos/driver.mjs" python "$Q/reg" "$W/llm_tools/${n}_dolos.csv" "$W/llm_tools/$n"
done
echo done
