#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace statflow {

// ---------- Welford online mean / sample variance (n-1) ----------
class Welford {
public:
    void add(double x);
    long long count() const { return n_; }
    double mean() const { return mean_; }
    // Sample variance with n-1 denominator; NaN when n < 2.
    double sample_variance() const;
    double sample_sd() const;
    double sum() const { return sum_; }
private:
    long long n_ = 0;
    double mean_ = 0.0;
    double m2_ = 0.0;
    double sum_ = 0.0;
};

// ---------- type 7 linear interpolation quantile on a sorted copy ----------
// h = (n - 1) * p; value = v[lo] + (h - lo) * (v[lo+1] - v[lo]).
// Exact quantiles require storing the full sorted column (O(n) extra memory; documented cost).
double quantile_type7(std::vector<double> values, double p);

// ---------- exact rational arithmetic (__int128) ----------
struct Frac {
    __int128 num = 0;
    __int128 den = 1;
};
Frac frac_make(__int128 num, __int128 den);
Frac frac_add(const Frac& a, const Frac& b);
Frac frac_sub(const Frac& a, const Frac& b);
Frac frac_mul(const Frac& a, const Frac& b);
Frac frac_div(const Frac& a, const Frac& b);
double frac_double(const Frac& a);
std::string frac_string(const Frac& a);  // reduced "p/q" or "p"

// Exact sample variance of integer scores: (n*sum(x^2) - sum(x)^2) / (n*(n-1)).
// Returns false when n < 2.
bool frac_sample_variance(const std::vector<long long>& scores, Frac& out);

// ---------- chi-square right-tail probability ----------
// Q(a, x) = regularized upper incomplete gamma function (series + Lentz continued fraction,
// Numerical Recipes / Cephes-style algorithm). df > 0, x >= 0.
double gamma_q(double a, double x);
// Survival function P(Chi2_df >= x) = Q(df/2, x/2); NaN when df <= 0.
double chi2_sf(double x, int df);

} // namespace statflow
