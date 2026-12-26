// Standalone probe for validating the in-house chi-square survival function against scipy.
// Reads pairs "x df" from stdin and prints Q(df/2, x/2) at 17 significant digits.
#include "../src/stats_math.h"
#include <cstdio>

int main() {
    double x = 0.0;
    int df = 0;
    while (std::scanf("%lf %d", &x, &df) == 2) {
        std::printf("%.17g\n", statflow::chi2_sf(x, df));
    }
    return 0;
}
