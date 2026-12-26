#include "stats_math.h"
#include <algorithm>
#include <cmath>
#include <limits>
#include <utility>

namespace statflow {

// ---------------- Welford ----------------
void Welford::add(double x) {
    ++n_;
    sum_ += x;
    double delta = x - mean_;
    mean_ += delta / static_cast<double>(n_);
    double delta2 = x - mean_;
    m2_ += delta * delta2;
}

double Welford::sample_variance() const {
    if (n_ < 2) return std::numeric_limits<double>::quiet_NaN();
    return m2_ / static_cast<double>(n_ - 1);
}

double Welford::sample_sd() const {
    double v = sample_variance();
    if (v != v) return v;
    return std::sqrt(v);
}

// ---------------- type 7 quantile ----------------
double quantile_type7(std::vector<double> values, double p) {
    const size_t n = values.size();
    if (n == 0) return std::numeric_limits<double>::quiet_NaN();
    std::sort(values.begin(), values.end());
    if (n == 1) return values[0];
    double h = static_cast<double>(n - 1) * p;
    size_t lo = static_cast<size_t>(std::floor(h));
    if (lo >= n - 1) return values[n - 1];
    double frac = h - static_cast<double>(lo);
    return values[lo] + frac * (values[lo + 1] - values[lo]);
}

// ---------------- rational ----------------
namespace {
__int128 iabs128(__int128 v) { return v < 0 ? -v : v; }

__int128 gcd128(__int128 a, __int128 b) {
    a = iabs128(a);
    b = iabs128(b);
    while (b != 0) {
        __int128 t = a % b;
        a = b;
        b = t;
    }
    return a;
}

Frac normalize(__int128 num, __int128 den) {
    Frac f;
    if (den == 0) { f.num = 0; f.den = 0; return f; }
    if (den < 0) { num = -num; den = -den; }
    __int128 g = gcd128(num, den);
    if (g == 0) g = 1;
    f.num = num / g;
    f.den = den / g;
    return f;
}

std::string i128_to_string(__int128 v) {
    if (v == 0) return "0";
    bool neg = v < 0;
    unsigned __int128 u = neg ? static_cast<unsigned __int128>(-v) : static_cast<unsigned __int128>(v);
    std::string s;
    while (u > 0) {
        s.push_back(static_cast<char>('0' + static_cast<int>(u % 10)));
        u /= 10;
    }
    if (neg) s.push_back('-');
    std::reverse(s.begin(), s.end());
    return s;
}
} // namespace

Frac frac_make(__int128 num, __int128 den) { return normalize(num, den); }

Frac frac_add(const Frac& a, const Frac& b) {
    return normalize(a.num * b.den + b.num * a.den, a.den * b.den);
}

Frac frac_sub(const Frac& a, const Frac& b) {
    return normalize(a.num * b.den - b.num * a.den, a.den * b.den);
}

Frac frac_mul(const Frac& a, const Frac& b) {
    return normalize(a.num * b.num, a.den * b.den);
}

Frac frac_div(const Frac& a, const Frac& b) {
    return normalize(a.num * b.den, a.den * b.num);
}

double frac_double(const Frac& a) {
    if (a.den == 0) return std::numeric_limits<double>::quiet_NaN();
    return static_cast<double>(a.num) / static_cast<double>(a.den);
}

std::string frac_string(const Frac& a) {
    if (a.den == 0) return "NaN";
    if (a.den == 1) return i128_to_string(a.num);
    return i128_to_string(a.num) + "/" + i128_to_string(a.den);
}

bool frac_sample_variance(const std::vector<long long>& scores, Frac& out) {
    const long long n = static_cast<long long>(scores.size());
    if (n < 2) return false;
    long long sum = 0;
    double sumsq_d = 0.0;
    // Use __int128 for exact sum of squares.
    __int128 sumsq = 0;
    for (long long x : scores) {
        sum += x;
        sumsq += static_cast<__int128>(x) * static_cast<__int128>(x);
    }
    (void)sumsq_d;
    __int128 n128 = n;
    __int128 numerator = n128 * sumsq - static_cast<__int128>(sum) * static_cast<__int128>(sum);
    __int128 denominator = n128 * (n128 - 1);
    out = normalize(numerator, denominator);
    return true;
}

// ---------------- regularized upper incomplete gamma Q(a, x) ----------------
double gamma_q(double a, double x) {
    if (!(a > 0.0)) return std::numeric_limits<double>::quiet_NaN();
    if (x <= 0.0) return 1.0;
    if (x < a + 1.0) {
        // Series representation for P(a, x), then Q = 1 - P.
        double ap = a;
        double sum = 1.0 / a;
        double del = sum;
        const int max_iter = 2000;
        const double eps = 1e-16;
        for (int n = 1; n <= max_iter; ++n) {
            ap += 1.0;
            del *= x / ap;
            sum += del;
            if (std::fabs(del) < std::fabs(sum) * eps) break;
        }
        double ln_gamma = std::lgamma(a);
        double p = sum * std::exp(-x + a * std::log(x) - ln_gamma);
        double q = 1.0 - p;
        if (q < 0.0) q = 0.0;
        if (q > 1.0) q = 1.0;
        return q;
    }
    // Lentz continued fraction for Q(a, x).
    const double FPMIN = 1e-300;
    double b = x + 1.0 - a;
    double c = 1.0 / FPMIN;
    double d = 1.0 / b;
    double h = d;
    const int max_iter = 2000;
    const double eps = 1e-16;
    for (int i = 1; i <= max_iter; ++i) {
        double an = -static_cast<double>(i) * (static_cast<double>(i) - a);
        b += 2.0;
        d = an * d + b;
        if (std::fabs(d) < FPMIN) d = FPMIN;
        c = b + an / c;
        if (std::fabs(c) < FPMIN) c = FPMIN;
        d = 1.0 / d;
        double del = d * c;
        h *= del;
        if (std::fabs(del - 1.0) < eps) break;
    }
    double ln_gamma = std::lgamma(a);
    double q = std::exp(-x + a * std::log(x) - ln_gamma) * h;
    if (q < 0.0) q = 0.0;
    if (q > 1.0) q = 1.0;
    return q;
}

double chi2_sf(double x, int df) {
    if (df <= 0) return std::numeric_limits<double>::quiet_NaN();
    if (x <= 0.0) return 1.0;
    return gamma_q(static_cast<double>(df) / 2.0, x / 2.0);
}

} // namespace statflow
