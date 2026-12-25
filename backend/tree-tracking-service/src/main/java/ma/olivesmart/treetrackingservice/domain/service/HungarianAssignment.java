package ma.olivesmart.treetrackingservice.domain.service;

import java.util.Arrays;

public final class HungarianAssignment {

    private HungarianAssignment() { }

    /** Matrice carrée de coûts ; renvoie pour chaque ligne la colonne choisie (coût total minimal). */
    public static int[] solve(double[][] cost) {
        int n = cost.length;
        double[] u = new double[n + 1], v = new double[n + 1];
        int[] p = new int[n + 1], way = new int[n + 1];
        for (int i = 1; i <= n; i++) {
            p[0] = i;
            int j0 = 0;
            double[] min = new double[n + 1];
            boolean[] used = new boolean[n + 1];
            Arrays.fill(min, Double.MAX_VALUE);
            do {
                used[j0] = true;
                int i0 = p[j0], j1 = 0;
                double delta = Double.MAX_VALUE;
                for (int j = 1; j <= n; j++) {
                    if (used[j]) continue;
                    double cur = cost[i0 - 1][j - 1] - u[i0] - v[j];
                    if (cur < min[j]) { min[j] = cur; way[j] = j0; }
                    if (min[j] < delta) { delta = min[j]; j1 = j; }
                }
                for (int j = 0; j <= n; j++) {
                    if (used[j]) { u[p[j]] += delta; v[j] -= delta; }
                    else min[j] -= delta;
                }
                j0 = j1;
            } while (p[j0] != 0);
            do {
                int j1 = way[j0];
                p[j0] = p[j1];
                j0 = j1;
            } while (j0 != 0);
        }
        int[] rowToCol = new int[n];
        for (int j = 1; j <= n; j++) rowToCol[p[j] - 1] = j - 1;
        return rowToCol;
    }
}