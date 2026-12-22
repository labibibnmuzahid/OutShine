// Usage: node driver.mjs language oldDir out.csv newDir [newDir...]
// Best registered file per new file under Dolos's similarity and under one-sided coverage (defaults: k = 23, w = 17).
import { Dolos } from "@dodona/dolos-lib";
import fs from "fs"; import path from "path";
const [lang, oldDir, out, ...newDirs] = process.argv.slice(2);
const list = d => fs.readdirSync(d).sort().map(f => path.join(d, f));
const oldF = list(oldDir), rows = ["set,query,sim,arg_sim,cover,arg_cover"]; let failed = 0; const t0 = Date.now();
for (const nd of newDirs) {
  const files = [...oldF, ...list(nd)];
  const report = await new Dolos({ language: lang }).analyzePaths(files);
  const by = new Map(report.files.map(f => [f.path, f]));
  const olds = oldF.map(p => by.get(p)).filter(Boolean);
  for (const p of list(nd)) {
    const q = by.get(p); if (!q) { failed++; continue; }
    let s = [0, ""], c = [0, ""];
    for (const o of olds) {
      const pr = report.getPair(q, o);
      if (pr.similarity > s[0]) s = [pr.similarity, path.basename(o.path)];
      const cv = Math.max(pr.leftCovered / Math.max(1, pr.leftTotal), pr.rightCovered / Math.max(1, pr.rightTotal));
      if (cv > c[0]) c = [cv, path.basename(o.path)];
    }
    rows.push([path.basename(nd), path.basename(p), s[0], s[1], c[0], c[1]].join(","));
  }
  console.log(path.basename(nd), list(nd).length, ((Date.now() - t0) / 1000).toFixed(1) + " s");
}
fs.writeFileSync(out, rows.join("\n") + "\n"); console.log("failed to parse", failed);
