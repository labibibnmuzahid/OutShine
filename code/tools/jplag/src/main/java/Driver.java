import de.jplag.*; import de.jplag.options.*; import de.jplag.merging.*;
import java.io.*; import java.util.*;
/** Usage: Driver lang newDir oldDir out.csv merging(0|1) normalize(0|1)
 *  Compares every submission in newDir with every one in oldDir (single files are submissions)
 *  and writes, per new submission, the best old match under the average and maximum similarity. */
public class Driver {
  public static void main(String[] a) throws Exception {
    Language lang = a[0].equals("java") ? new de.jplag.java.JavaLanguage() : new de.jplag.python3.PythonLanguage();
    MergingOptions m = new MergingOptions().withEnabled(a[4].equals("1"));
    JPlagOptions o = new JPlagOptions(lang, Set.of(new File(a[1])), Set.of(new File(a[2])))
        .withSimilarityThreshold(0).withMaximumNumberOfComparisons(JPlagOptions.SHOW_ALL_COMPARISONS)
        .withMergingOptions(m).withNormalize(a[5].equals("1"));
    long t0 = System.nanoTime(); JPlagResult r = JPlag.run(o); double sec = (System.nanoTime() - t0) / 1e9;
    Map<String, double[]> best = new TreeMap<>(); Map<String, String[]> arg = new HashMap<>();
    for (JPlagComparison c : r.getAllComparisons()) {
      Submission x = c.firstSubmission(), y = c.secondSubmission();
      if (x.isNew() == y.isNew()) continue;
      if (!x.isNew()) { Submission t = x; x = y; y = t; }
      double[] b = best.computeIfAbsent(x.getName(), k -> new double[]{0, 0}); String[] g = arg.computeIfAbsent(x.getName(), k -> new String[]{"", ""});
      if (c.similarity() > b[0]) { b[0] = c.similarity(); g[0] = y.getName(); }
      if (c.maximalSimilarity() > b[1]) { b[1] = c.maximalSimilarity(); g[1] = y.getName(); }
    }
    try (PrintWriter w = new PrintWriter(a[3])) {
      w.println("query,avg,arg_avg,max,arg_max");
      for (var e : best.entrySet()) w.println(e.getKey() + "," + e.getValue()[0] + "," + arg.get(e.getKey())[0] + "," + e.getValue()[1] + "," + arg.get(e.getKey())[1]);
    }
    System.out.printf("%s: %d submissions, %d comparisons, %.1f s%n", a[1], r.getNumberOfSubmissions(), r.getAllComparisons().size(), sec);
  }
}
