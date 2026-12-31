//! Exact certificates for binary64 inverses and solutions. They never replace a production solver on
//! their own: `exact_least_squares` yields a solution only to a caller that explicitly asked for one.
use crate::kernels::AccuracyReview;
use num_bigint::BigInt;
use num_rational::BigRational as Q;
use num_traits::{One, Signed, ToPrimitive, Zero};

/// Reason returned when the caller's `proceed` callback stopped an elimination.
pub const INTERRUPTED: &str = "interrupted";

/// Returns an exact comparison and a rounded display value, or a reason for abstaining.
pub fn assess_inverse(
    a: &[f64],
    x: &[f64],
    n: usize,
    target: f64,
) -> Result<(bool, f64), &'static str> {
    review_inverse(a, x, n, target, &mut AccuracyReview::default())
}

pub fn review_inverse(
    a: &[f64],
    x: &[f64],
    n: usize,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review.block_proof = false;
    let blocks = if review.enabled && (25..=AccuracyReview::SIZE_LIMIT).contains(&n)
        && a.len() == n * n && x.len() == n * n
    {
        crate::kernels::diagonal_blocks(a, n)
    } else {
        None
    };
    review.admit(
        n,
        "dimension_limit",
        || match &blocks {
            Some(parts) => 2 * n * n + 2 * parts.iter().map(|b| b.len().pow(3)).sum::<usize>(),
            None => 2 * n * n * n,
        },
        a.iter().chain(x).copied(),
    )?;
    if n == 0 || a.len() != n * n || x.len() != n * n || target < 0.0 {
        return Err("invalid_input");
    }
    let limit = Q::from_float(target).ok_or("non_finite")?;
    if let Some(parts) = blocks {
        let answer = compare_blocks(a, x, n, &parts, limit)?;
        review.block_proof = true;
        return Ok(answer);
    }
    let (rows, d) = inverse_rows(a, n)?;
    compare(&rows, &d, x, n, limit)
}

fn inverse_rows(a: &[f64], n: usize) -> Result<(Vec<Vec<BigInt>>, BigInt), &'static str> {
    let rational = |v| Q::from_float(v).ok_or("non_finite");
    // Clear powers-of-two denominators by row. Fraction-free elimination on
    // [D A | D] gives [d I | B] with A B = d I, including after pivot swaps.
    let mut rows = Vec::with_capacity(n);
    for (i, row) in a.chunks_exact(n).enumerate() {
        let values = row
            .iter()
            .copied()
            .map(rational)
            .collect::<Result<Vec<_>, _>>()?;
        let scale = values.iter().map(Q::denom).max().unwrap();
        let mut r: Vec<BigInt> = values
            .iter()
            .map(|v| v.numer() * (scale / v.denom()))
            .collect();
        r.resize(2 * n, BigInt::zero());
        r[n + i] = scale.clone();
        rows.push(r);
    }
    let (d, pivots) = reduce(&mut rows, n, &|| true)?;
    if pivots.len() != n {
        return Err("singular");
    }
    Ok((rows, d))
}

// Each inverse block has its own signed denominator. The largest error
// column and largest reference column can belong to different blocks.
fn compare_blocks(
    a: &[f64],
    x: &[f64],
    n: usize,
    parts: &[Vec<usize>],
    limit: Q,
) -> Result<(bool, f64), &'static str> {
    let mut diff = Q::zero();
    let mut norm = Q::zero();
    let mut member = vec![false; n];
    for indices in parts {
        let b = indices.len();
        let mut block = Vec::with_capacity(b * b);
        for &i in indices {
            member[i] = true;
            block.extend(indices.iter().map(|&j| a[i * n + j]));
        }
        let (rows, d) = inverse_rows(&block, b)?;
        for (j, &col) in indices.iter().enumerate() {
            let mut reference = BigInt::zero();
            let mut error = Q::zero();
            for (i, &row) in indices.iter().enumerate() {
                let numerator = &rows[i][b + j];
                reference += numerator.abs();
                let value = Q::from_float(x[row * n + col]).ok_or("non_finite")?;
                error += (value * &d - numerator).abs();
            }
            error /= d.abs();
            // Outside this block the reference is exactly zero, but X
            // is a candidate and must be checked across the whole column.
            for row in 0..n {
                let value = x[row * n + col];
                if !member[row] && value != 0.0 {
                    error += Q::from_float(value.abs()).ok_or("non_finite")?;
                }
            }
            diff = diff.max(error);
            norm = norm.max(Q::new(reference, d.abs()));
        }
        for &i in indices {
            member[i] = false;
        }
    }
    let err = diff / norm;
    Ok((err <= limit, err.to_f64().unwrap_or(f64::INFINITY)))
}

// Fraction-free Gauss-Jordan on a rectangular coefficient block and any RHS.
// Pivot columns form d I on the independent rows, even when free columns occur.
// `proceed` is polled before every row update, so a deadline can stop the elimination.
fn reduce(
    rows: &mut [Vec<BigInt>],
    n: usize,
    proceed: &dyn Fn() -> bool,
) -> Result<(BigInt, Vec<usize>), &'static str> {
    let mut d = BigInt::one();
    let mut pivots = Vec::new();
    for col in 0..n {
        let k = pivots.len();
        let Some(p) = (k..rows.len()).find(|&i| !rows[i][col].is_zero()) else {
            continue;
        };
        pivots.push(col);
        rows.swap(k, p);
        let pivot = rows[k].clone();
        for (i, row) in rows.iter_mut().enumerate() {
            if i == k {
                continue;
            }
            if !proceed() {
                return Err(INTERRUPTED);
            }
            let factor = row[col].clone();
            for (v, w) in row.iter_mut().zip(&pivot) {
                *v = (&pivot[col] * &*v - &factor * w) / &d;
            }
        }
        d = pivot[col].clone();
    }
    Ok((d, pivots))
}

// Scale a whole matrix to integers, preserving its actual binary64 entries.
fn dyadic_matrix(values: &[f64]) -> Option<(Vec<BigInt>, BigInt)> {
    let q = values
        .iter()
        .map(|&x| Q::from_float(x))
        .collect::<Option<Vec<_>>>()?;
    let d = q.iter().map(Q::denom).max()?.clone();
    Some((q.iter().map(|x| x.numer() * (&d / x.denom())).collect(), d))
}

/// Exact bounds, displayed endpoints rounded only after the comparison.
/// With R=I-AX and r=||R||_1<1, A is invertible and
/// r(1-r)/(||A||_1 ||X||_1) <= ||A^-1-X||_1/||A^-1||_1 <= r.
pub fn inverse_bounds(a: &[f64], x: &[f64], n: usize, target: f64) -> Option<(bool, f64, f64)> {
    if !(25..=64).contains(&n) || a.len() != n * n || x.len() != n * n || target < 0. {
        return None;
    }
    let t = Q::from_float(target)?;
    let (a, da) = dyadic_matrix(a)?;
    let (x, dx) = dyadic_matrix(x)?;
    let unit = da * dx;
    let mut residual = BigInt::zero();
    let mut an = BigInt::zero();
    let mut xn = BigInt::zero();
    for j in 0..n {
        let mut col = BigInt::zero();
        an = an.max((0..n).map(|i| a[i * n + j].abs()).sum());
        xn = xn.max((0..n).map(|i| x[i * n + j].abs()).sum());
        for i in 0..n {
            let mut v = if i == j { unit.clone() } else { BigInt::zero() };
            for k in 0..n {
                if !a[i * n + k].is_zero() {
                    v -= &a[i * n + k] * &x[k * n + j];
                }
            }
            col += v.abs();
        }
        residual = residual.max(col);
        if residual >= unit {
            return None;
        }
    }
    let lo = Q::new(&residual * (&unit - &residual), &unit * an * xn);
    let hi = Q::new(residual, unit);
    if lo <= t && t < hi {
        return None;
    }
    Some((hi <= t, lo.to_f64()?, hi.to_f64()?))
}

/// Eliminate only exactly zero and proportional rows/columns. If the
/// remaining minor is small, its rank is the rank of the entire matrix.
pub fn structural_rank(a: &[f64], m: usize, n: usize) -> Option<usize> {
    if m.max(n) <= 24 || m.min(n) == 0 || m.checked_mul(n)? != a.len() || a.len() > 8192 {
        return None;
    }
    let mut rows: Vec<_> = (0..m).collect();
    let mut cols: Vec<_> = (0..n).collect();
    let unique = |vectors: usize, len: usize, transpose: bool| -> Option<Vec<usize>> {
        let mut seen = std::collections::BTreeSet::new();
        let mut keep = Vec::new();
        for i in 0..vectors {
            let at = |j| {
                if transpose {
                    a[j * n + i]
                } else {
                    a[i * n + j]
                }
            };
            let Some(pivot) = (0..len).map(at).find(|&x| x != 0.) else {
                continue;
            };
            let d = Q::from_float(pivot)?;
            let key = (0..len)
                .map(|j| Q::from_float(at(j)).map(|v| v / &d))
                .collect::<Option<Vec<_>>>()?;
            if seen.insert(key) {
                keep.push(i);
                if keep.len() > 24 {
                    return None;
                }
            }
        }
        Some(keep)
    };
    if m > 24 {
        rows = unique(m, n, false)?;
    }
    if n > 24 {
        cols = unique(n, m, true)?;
    }
    if rows.is_empty() || cols.is_empty() {
        return Some(0);
    }
    let minor: Vec<_> = rows
        .iter()
        .flat_map(|&i| cols.iter().map(move |&j| a[i * n + j]))
        .collect();
    exact_rank(&minor, rows.len(), cols.len()).ok()
}

/// Rank only, for a failed LU/QR guard or a truncated SVD without an
/// accuracy request. Scaling each row by a power of two preserves rank.
pub fn exact_rank(a: &[f64], m: usize, n: usize) -> Result<usize, &'static str> {
    AccuracyReview::automatic().admit(
        m.max(n),
        "dimension_limit",
        || m * n * m.min(n),
        a.iter().copied(),
    )?;
    if m.min(n) == 0 || a.len() != m * n {
        return Err("invalid_input");
    }
    let mut rows = Vec::with_capacity(m);
    for row in a.chunks_exact(n) {
        let values = row
            .iter()
            .map(|&v| Q::from_float(v).ok_or("non_finite"))
            .collect::<Result<Vec<_>, _>>()?;
        let scale = values.iter().map(Q::denom).max().unwrap();
        rows.push(
            values
                .iter()
                .map(|v| v.numer() * (scale / v.denom()))
                .collect(),
        );
    }
    Ok(reduce(&mut rows, n, &|| true)?.1.len())
}

// Integers on one common dyadic scale (which preserves the least-squares minimizer), with the exact
// normal equations [AᵀA | Aᵀb]: no floating-point conditioning penalty.
struct NormalSystem {
    a: Vec<BigInt>,
    b: Vec<BigInt>,
    scale: BigInt,
    rows: Vec<Vec<BigInt>>,
}

fn normal_system(
    a: &[f64],
    b: &[f64],
    (m, n, k): (usize, usize, usize),
) -> Result<NormalSystem, &'static str> {
    let joined: Vec<f64> = a.iter().chain(b).copied().collect();
    let (mut a, scale) = dyadic_matrix(&joined).ok_or("non_finite")?;
    let b = a.split_off(m * n);
    let rows = normal_rows(&a, &b, (m, n, k));
    Ok(NormalSystem { a, b, scale, rows })
}

fn normal_rows(a: &[BigInt], b: &[BigInt], (m, n, k): (usize, usize, usize)) -> Vec<Vec<BigInt>> {
    let mut rows = vec![vec![BigInt::zero(); n + k]; n];
    for i in 0..m {
        for (j, row) in rows.iter_mut().enumerate() {
            for (v, w) in row
                .iter_mut()
                .zip(a[i * n..(i + 1) * n].iter().chain(&b[i * k..(i + 1) * k]))
            {
                *v += &a[i * n + j] * w;
            }
        }
    }
    rows
}

// For m<n the minimum-norm minimizer belongs to range(A^T). Write it as
// X=A^T Y. Minimize ||G Y-B|| with G=A A^T in m dimensions. Scaling A and
// B together leaves X unchanged. All products below are over integers.
fn review_wide(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    (m, n, k): (usize, usize, usize),
    retained: Option<usize>,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    let joined: Vec<_> = a.iter().chain(b).copied().collect();
    let (data, _) = dyadic_matrix(&joined).ok_or("non_finite")?;
    let (a, b) = data.split_at(m * n);
    let mut gram = vec![BigInt::zero(); m * m];
    for i in 0..m {
        for j in 0..=i {
            let dot: BigInt = (0..n).map(|l| &a[i * n + l] * &a[j * n + l]).sum();
            gram[i * m + j] = dot.clone();
            gram[j * m + i] = dot;
        }
    }
    let mut rows: Vec<Vec<_>> = gram
        .chunks_exact(m)
        .zip(b.chunks_exact(k))
        .map(|(g, rhs)| g.iter().chain(rhs).cloned().collect())
        .collect();
    let (mut d, pivots) = reduce(&mut rows, m, &|| true)?;
    let rank = pivots.len();
    review.system_rank = Some(rank);
    if retained.is_some_and(|r| rank != r) {
        return Err("rank_mismatch");
    }
    // For inconsistent data solve G^T G Y=G^T B. It has the same null
    // space as G and A^T, so free variables can be zero in either system.
    if rows[rank..]
        .iter()
        .any(|row| row[m..].iter().any(|v| !v.is_zero()))
    {
        rows = normal_rows(&gram, b, (m, m, k));
        let (den, cols) = reduce(&mut rows, m, &|| true)?;
        if cols != pivots {
            return Err("singular");
        }
        d = den;
    }
    let mut numerators = vec![vec![BigInt::zero(); k]; n];
    for (i, &p) in pivots.iter().enumerate() {
        for (j, row) in numerators.iter_mut().enumerate() {
            for (v, y) in row.iter_mut().zip(&rows[i][m..]) {
                *v += &a[p * n + j] * y;
            }
        }
    }
    compare(
        &numerators,
        &d,
        x,
        k,
        Q::from_float(target).ok_or("non_finite")?,
    )
}

/// Exact full-column-rank least-squares minimizer X* = N / d of the stored binary64 data. It both
/// supplies a candidate and checks it, so one elimination serves the solve and its verification.
pub struct ExactLeastSquares {
    shape: (usize, usize, usize),
    system: NormalSystem,
    d: BigInt,
}

/// Solve exactly within the work budget, charged at every size and before any elimination. The rank of
/// the stored matrix is left in `review` whenever elimination completed. Err: `dimension_limit`,
/// `work_budget`, `rank_deficient`, `interrupted`, `non_finite` or `invalid_input`.
pub fn exact_least_squares(
    a: &[f64],
    b: &[f64],
    shape: (usize, usize, usize),
    review: &mut AccuracyReview,
    proceed: &dyn Fn() -> bool,
) -> Result<ExactLeastSquares, &'static str> {
    review.system_rank = None;
    let (m, n, k) = shape;
    if m.min(n).min(k) == 0 || m < n || a.len() != m * n || b.len() != m * k {
        return Err("invalid_input");
    }
    review.charge(
        m.max(k),
        "dimension_limit",
        || n * (n + k) * (m + 2 * n),
        a.iter().chain(b).copied(),
    )?;
    let mut system = normal_system(a, b, shape)?;
    let (d, pivots) = reduce(&mut system.rows, n, proceed)?;
    review.system_rank = Some(pivots.len());
    if pivots.len() != n {
        return Err("rank_deficient");
    }
    Ok(ExactLeastSquares { shape, system, d })
}

impl ExactLeastSquares {
    /// Every component rounded once, to the nearest binary64 (ties to even, gradual underflow).
    /// None if a component exceeds the finite range.
    pub fn nearest(&self) -> Option<Vec<f64>> {
        let (_, n, k) = self.shape;
        let mut x = Vec::with_capacity(n * k);
        for row in &self.system.rows {
            for v in &row[n..] {
                // Unreduced on purpose: to_f64 rounds the quotient correctly and the gcd is costly.
                let f = Q::new_raw(v.clone(), self.d.clone()).to_f64()?;
                if !f.is_finite() {
                    return None;
                }
                x.push(f + 0.0); // no negative zero from an underflowing component
            }
        }
        Some(x)
    }

    /// Exact comparison of ‖X − X*‖₁ / ‖X*‖₁ with the target, as in `review_system`.
    pub fn compare(&self, x: &[f64], target: f64) -> Result<(bool, f64), &'static str> {
        let limit = Q::from_float(target).ok_or("non_finite")?;
        compare(&self.system.rows, &self.d, x, self.shape.2, limit)
    }

    /// Largest ‖x − x*‖∞ / ‖x*‖∞ over the right-hand sides (0 if both vanish), rounded for display.
    pub fn relative_inf(&self, x: &[f64]) -> Option<f64> {
        let (_, n, k) = self.shape;
        let (x, dx) = dyadic_matrix(x)?;
        let mut worst = 0.0f64;
        for j in 0..k {
            let (mut diff, mut size) = (BigInt::zero(), BigInt::zero());
            for (i, row) in self.system.rows.iter().enumerate() {
                diff = diff.max((&x[i * k + j] * &self.d - &row[n + j] * &dx).abs());
                size = size.max(row[n + j].abs());
            }
            if !size.is_zero() {
                worst = worst.max(Q::new_raw(diff, size * &dx).to_f64()?);
            } else if !diff.is_zero() {
                return Some(f64::INFINITY);
            }
        }
        Some(worst)
    }

    /// Residual norms ‖b − A·x‖₂ and the largest optimality measure ‖Aᵀr‖₂ / (‖A‖_F(‖r‖₂ + ‖A‖_F‖x‖₂))
    /// of the given vector itself. Sums are exact; only square roots and the final quotient round, so
    /// intermediate overflow or underflow cannot make a bad vector look optimal.
    pub fn optimality(&self, x: &[f64]) -> Option<(f64, Vec<f64>)> {
        let (m, n, k) = self.shape;
        let NormalSystem { a, b, scale, .. } = &self.system;
        let (x, dx) = dyadic_matrix(x)?;
        let square = |v: &[BigInt]| v.iter().map(|t| t * t).sum::<BigInt>();
        let afro = Scaled::sqrt(&square(a));
        let (mut eta, mut norms) = (0.0f64, Vec::with_capacity(k));
        for j in 0..k {
            let r: Vec<BigInt> = (0..m)
                .map(|i| {
                    let ax: BigInt = (0..n).map(|c| &a[i * n + c] * &x[c * k + j]).sum();
                    &b[i * k + j] * &dx - ax
                })
                .collect();
            let atr: Vec<BigInt> = (0..n)
                .map(|c| (0..m).map(|i| &a[i * n + c] * &r[i]).sum())
                .collect();
            let col: Vec<BigInt> = (0..n).map(|c| x[c * k + j].clone()).collect();
            let rn = Scaled::sqrt(&square(&r));
            let den = afro.mul(rn.add(afro.mul(Scaled::sqrt(&square(&col)))));
            eta = eta.max(Scaled::sqrt(&square(&atr)).ratio(den));
            norms.push(rn.ratio(Scaled::from_int(&(scale * &dx))));
        }
        Some((eta, norms))
    }
}

/// Positive real m·2^e with m in [2^52, 2^53) or zero: 53-bit precision without a range limit.
#[derive(Clone, Copy)]
struct Scaled {
    m: f64,
    e: i64,
}

impl Scaled {
    fn norm(m: f64, e: i64) -> Self {
        if m == 0.0 {
            return Scaled { m, e: 0 };
        }
        let shift = 1075 - ((m.to_bits() >> 52) & 2047) as i64;
        Scaled { m: f64::from_bits((m.to_bits() & ((1 << 52) - 1)) | (1075 << 52)), e: e - shift }
    }
    fn from_int(v: &BigInt) -> Self {
        let drop = (v.bits() as i64 - 62).max(0);
        Self::norm((v.abs() >> drop as usize).to_i64().unwrap() as f64, drop)
    }
    fn sqrt(v: &BigInt) -> Self {
        let s = Self::from_int(v);
        if s.e.rem_euclid(2) == 0 { Self::norm(s.m.sqrt(), s.e.div_euclid(2)) }
        else { Self::norm((s.m * 2.0).sqrt(), (s.e - 1).div_euclid(2)) }
    }
    fn mul(self, o: Self) -> Self {
        Self::norm(self.m * o.m, self.e + o.e)
    }
    fn add(self, o: Self) -> Self {
        if self.m == 0.0 { return o; }
        if o.m == 0.0 { return self; }
        let (hi, lo) = if self.e >= o.e { (self, o) } else { (o, self) };
        let gap = hi.e - lo.e;
        Self::norm(hi.m + if gap > 1000 { 0.0 } else { lo.m * pow2(-gap) }, hi.e)
    }
    /// self / other as binary64, 0 for 0/0 (a zero residual of a zero problem).
    fn ratio(self, o: Self) -> f64 {
        if self.m == 0.0 { return 0.0; }
        if o.m == 0.0 { return f64::INFINITY; }
        let (q, e) = (self.m / o.m, self.e - o.e);
        if e > 1100 { f64::INFINITY } else if e < -1200 { 0.0 }
        else { q * pow2(e / 2) * pow2(e - e / 2) }
    }
}

fn pow2(e: i64) -> f64 {
    f64::from_bits(((e + 1023) as u64) << 52)
}

/// Check against the exact least-squares minimizer. A supplied rank requests
/// the minimum-norm solution only if the SVD retained every nonzero direction.
pub fn assess_system(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    rank: Option<usize>,
    target: f64,
) -> Result<(bool, f64), &'static str> {
    review_system(a, b, x, shape, rank, target, &mut AccuracyReview::default())
}

pub fn review_system(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    rank: Option<usize>,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review_minimum_norm(a, b, x, shape, Some(rank.unwrap_or(shape.1)), target, review)
}

/// Certify the returned candidate against the original minimum-norm
/// minimizer even when SVD intentionally retained another rank.
pub fn review_original_lstsq(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review_minimum_norm(a, b, x, shape, None, target, review)
}

fn review_minimum_norm(
    a: &[f64],
    b: &[f64],
    x: &[f64],
    shape: (usize, usize, usize),
    required_rank: Option<usize>,
    target: f64,
    review: &mut AccuracyReview,
) -> Result<(bool, f64), &'static str> {
    review.system_rank = None;
    let (m, n, k) = shape;
    review.admit(
        m.max(n).max(k),
        "dimension_limit",
        || {
            let dense = n * (n + k) * (m + 2 * n);
            if required_rank.is_none() && m < n {
                // G=A A^T, projection, two eliminations and the possible
                // inconsistent-RHS normal system, all on the smaller axis.
                dense.min(m * n * (m + k) + 5 * m * m * (m + k) + n * k)
            } else {
                dense
            }
        },
        a.iter().chain(b).chain(x).copied(),
    )?;
    if m.min(n).min(k) == 0
        || a.len() != m * n
        || b.len() != m * k
        || x.len() != n * k
        || target < 0.0
    {
        return Err("invalid_input");
    }
    if m < n {
        return review_wide(a, b, x, shape, required_rank, target, review);
    }
    let NormalSystem { mut rows, .. } = normal_system(a, b, shape)?;
    let (mut d, pivots) = reduce(&mut rows, n, &|| true)?;
    review.system_rank = Some(pivots.len());
    if required_rank.is_some_and(|r| pivots.len() != r) {
        return Err("rank_mismatch");
    }
    if pivots.len() < n {
        // Complete the normal equations with x perpendicular to each null
        // vector d e_free - sum_i rows[i][free] e_pivot[i].
        let free = (0..n).filter(|j| !pivots.contains(j));
        for (i, j) in free.enumerate() {
            let mut constraint = vec![BigInt::zero(); n + k];
            constraint[j] = d.clone();
            for (r, &p) in pivots.iter().enumerate() {
                constraint[p] = -&rows[r][j];
            }
            rows[pivots.len() + i] = constraint;
        }
        let (den, cols) = reduce(&mut rows, n, &|| true)?;
        if cols.len() != n {
            return Err("singular");
        }
        d = den;
    }
    compare(&rows, &d, x, k, Q::from_float(target).ok_or("non_finite")?)
}

fn compare(
    rows: &[Vec<BigInt>],
    d: &BigInt,
    x: &[f64],
    k: usize,
    limit: Q,
) -> Result<(bool, f64), &'static str> {
    let n = rows.len();
    // Compare ||d X - B||_1 / ||B||_1 without rounding either norm.
    let mut diff = Q::zero();
    let mut norm = BigInt::zero();
    for j in 0..k {
        let mut col = Q::zero();
        let mut reference = BigInt::zero();
        for i in 0..n {
            // Numerators occupy the last k columns, with or without a pivot block.
            let b = &rows[i][rows[i].len() - k + j];
            reference += b.abs();
            col += (Q::from_float(x[i * k + j]).ok_or("non_finite")? * d - b).abs();
        }
        norm = norm.max(reference);
        diff = diff.max(col);
    }
    if norm.is_zero() {
        return if diff.is_zero() {
            Ok((true, 0.))
        } else {
            Err("zero_reference")
        };
    }
    let err = diff / norm;
    Ok((err <= limit, err.to_f64().unwrap_or(f64::INFINITY)))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inverse_blocks_use_global_columns_and_all_candidate_entries() {
        let n = 25;
        let mut a = vec![0.; n*n];
        let mut x = a.clone();
        for i in 0..n {
            a[i*n+i] = 1.;
            x[i*n+i] = 1.;
        }
        // Interleaved upper triangular block: ignoring the one-way edge is unsound.
        a[24] = 0.5;
        x[24] = -0.5;
        a[n+1] = -0.125;
        x[n+1] = -8.;
        // ||A^-1||_1 = 8 in column 1. The maximum error is in column 24,
        // including two contributions from outside the block.
        x[24] += 0.25;
        x[2*n+24] = -0.25;
        x[3*n+24] = 0.5;
        let mut review = AccuracyReview::automatic();
        assert_eq!(review_inverse(&a, &x, n, 0.125, &mut review), Ok((true, 0.125)));
        assert!(review.block_proof());
        assert_eq!(review_inverse(&a, &x, n, 0.124, &mut AccuracyReview::automatic()), Ok((false, 0.125)));
        x[2*n+24] = f64::INFINITY;
        assert_eq!(review_inverse(&a, &x, n, 1., &mut AccuracyReview::automatic()), Err("non_finite"));
        x[2*n+24] = 0.;
        a[24*n+24] = 0.;
        assert_eq!(review_inverse(&a, &x, n, 1., &mut AccuracyReview::automatic()), Err("singular"));
    }

    #[test]
    fn inverse_blocks_match_dense_with_pivots_and_enforce_limits() {
        let n = 32;
        let mut a = vec![0.; n*n];
        let mut x = a.clone();
        for i in 0..n/2 {
            let j = i+n/2;
            a[i*n+j] = 3.;
            a[j*n+i] = -2.;
            a[j*n+j] = i as f64;
            x[i*n+j] = -0.5;
            x[j*n+i] = 1./3.;
            x[i*n+i] = i as f64 / 6.;
        }
        let (rows, d) = inverse_rows(&a, n).unwrap();
        let dense = compare(&rows, &d, &x, n, Q::zero());
        assert_eq!(review_inverse(&a, &x, n, 0., &mut AccuracyReview::automatic()), dense);
        assert_eq!(assess_inverse(&a, &x, n, 0.), Err("dimension_limit"));
        assert_eq!(review_inverse(&[], &[], 129, 0., &mut AccuracyReview::automatic()), Err("dimension_limit"));
        let mut big = vec![0.; 128*128];
        for i in 0..128 { big[129*i] = 1.; }
        big[0] = f64::from_bits(1);
        assert_eq!(review_inverse(&big, &big, 128, 1., &mut AccuracyReview::automatic()), Err("work_budget"));
    }

    #[test]
    fn exact_system_checks() {
        // Independent RHS, relative matrix 1-norm and exact equality at target.
        let a = [0., 2., 1., 0.];
        let b = [0., 2., 1., 1.];
        let x = [1., 1.25, 0., 1.25];
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), None, 0.25),
            Ok((true, 0.25))
        );
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), None, 0.2),
            Ok((false, 0.25))
        );
        // A nonzero least-squares residual is compatible with an exact solution.
        assert_eq!(
            assess_system(&[1., 1.], &[1., 3.], &[2.], (2, 1, 1), None, 0.),
            Ok((true, 0.))
        );
        // Free first column; equal residuals but only one solution is minimum norm.
        let fit = |x: &[f64]| {
            assess_system(
                &[0., 1., 1., 0., 2., 2.],
                &[2., 4.],
                x,
                (2, 3, 1),
                Some(1),
                0.,
            )
        };
        assert_eq!(fit(&[0., 1., 1.]), Ok((true, 0.)));
        assert_eq!(fit(&[0., 0., 2.]), Ok((false, 1.)));
        assert_eq!(
            assess_system(&a, &b, &x, (2, 2, 2), Some(1), 1.),
            Err("rank_mismatch")
        );
        assert_eq!(
            assess_system(&[0.], &[1.], &[0.], (1, 1, 1), Some(0), 0.),
            Ok((true, 0.))
        );
        assert_eq!(
            assess_system(&[1.], &[0.], &[1.], (1, 1, 1), None, 0.),
            Err("zero_reference")
        );
        assert_eq!(
            assess_system(&[1.; 17], &[1.; 17], &[1.], (17, 1, 1), None, 0.),
            Err("dimension_limit")
        );
    }
    fn solve(a: &[f64], b: &[f64], shape: (usize, usize, usize)) -> Result<ExactLeastSquares, &'static str> {
        exact_least_squares(a, b, shape, &mut AccuracyReview::automatic(), &|| true)
    }

    #[test]
    fn exact_solution_is_rounded_to_nearest() {
        // One unknown: x* = b / a, so hardware division is an independent correctly rounded reference.
        let tiny = f64::from_bits(1);
        for (a, b) in [(3., 1.), (3., -2.), (49., 1.), (1e200, 1e-100), (3., 5. * tiny), (-7., tiny), (2., 3. * tiny), (0.1, 0.3)] {
            let x = solve(&[a, 0.], &[b, 0.], (2, 1, 1)).unwrap().nearest().unwrap();
            assert_eq!(x[0], b / a, "{b:e} / {a:e}");
        }
        // Largest finite result, and one that rounds past it.
        assert_eq!(solve(&[1., 0.], &[f64::MAX, 0.], (2, 1, 1)).unwrap().nearest(), Some(vec![f64::MAX]));
        assert!(solve(&[0.5, 0.], &[f64::MAX, 0.], (2, 1, 1)).unwrap().nearest().is_none());
    }

    #[test]
    fn exact_solution_measures_the_returned_vector() {
        // Residual (-1, 1) at x* = 2. The same solution object rejects a perturbed vector.
        let s = solve(&[1., 1.], &[1., 3.], (2, 1, 1)).unwrap();
        assert_eq!(s.nearest(), Some(vec![2.]));
        assert_eq!(s.optimality(&[2.]), Some((0., vec![2f64.sqrt()])));
        assert_eq!(s.compare(&[2.5], 0.25), Ok((true, 0.25)));
        assert_eq!(s.compare(&[2.5], 0.2), Ok((false, 0.25)));
        assert_eq!(s.relative_inf(&[2.5]), Some(0.25));
        // Aᵀr = -1, ‖A‖_F = √2, ‖r‖ = √2.5
        let (eta, _) = s.optimality(&[2.5]).unwrap();
        assert!((eta - 1. / (2f64.sqrt() * (2.5f64.sqrt() + 2f64.sqrt() * 2.5))).abs() < 1e-16);
        // Entries whose squares leave the f64 range: a wrong vector must not look optimal.
        for big in [1e-300, 1e300] {
            let s = solve(&[big, 0.], &[big, 0.], (2, 1, 1)).unwrap();
            assert_eq!(s.optimality(&[1.]).unwrap().0, 0.);
            assert!((s.optimality(&[2.]).unwrap().0 - 1. / 3.).abs() < 1e-15);
        }
        // Two right-hand sides share the elimination; a zero one has exactly zero error.
        let s = solve(&[1., 0., 0., 1., 0., 0.], &[3., 0., 4., 0., 0., 0.], (3, 2, 2)).unwrap();
        assert_eq!(s.nearest(), Some(vec![3., 0., 4., 0.]));
        assert_eq!(s.compare(&[3., 0., 4., 0.], 0.), Ok((true, 0.)));
        assert_eq!(s.relative_inf(&[3., 1., 4., 0.]), Some(f64::INFINITY));
    }

    #[test]
    fn exact_solution_refuses_before_or_during_elimination() {
        let reason = |r: Result<ExactLeastSquares, &'static str>| r.err().unwrap();
        assert_eq!(reason(solve(&[1., 2., 2., 4., 3., 6.], &[1.; 3], (3, 2, 1))), "rank_deficient");
        assert_eq!(reason(solve(&[1.; 129], &[1.; 129], (129, 1, 1))), "dimension_limit");
        assert_eq!(reason(solve(&[f64::NAN, 1.], &[1.; 2], (2, 1, 1))), "non_finite");
        assert_eq!(reason(solve(&[1., 1.], &[1.], (1, 2, 1))), "invalid_input");
        // A small matrix with a huge exponent range is charged too (the <=24 shortcut does not apply).
        let mut a = vec![0.; 24 * 23];
        for i in 0..23 {
            a[i * 24] = if i % 2 == 0 { 1e300 } else { 1e-300 };
        }
        let mut review = AccuracyReview::automatic();
        assert_eq!(reason(exact_least_squares(&a, &[1.; 24], (24, 23, 1), &mut review, &|| true)), "work_budget");
        assert!(review.budget().unwrap().0 > AccuracyReview::WORK_LIMIT && review.system_rank().is_none());
        // The callback is polled inside the elimination, not only around it.
        let polls = std::cell::Cell::new(0);
        let stop = || { polls.set(polls.get() + 1); polls.get() < 3 };
        let r = exact_least_squares(&[1., 0., 0., 0., 2., 0., 0., 0., 3., 1., 1., 1.], &[1.; 4], (4, 3, 1), &mut AccuracyReview::automatic(), &stop);
        assert_eq!((reason(r), polls.get()), (INTERRUPTED, 3));
    }

    #[test]
    fn exact_boundary_and_swap() {
        let a = [0., 2., 1., 0.];
        let x = [0., 1., 0.75, 0.];
        assert_eq!(assess_inverse(&a, &x, 2, 0.25), Ok((true, 0.25)));
        assert_eq!(assess_inverse(&a, &x, 2, 0.24), Ok((false, 0.25)));
        assert_eq!(assess_inverse(&[0.], &[1.], 1, 0.), Err("singular"));
        assert_eq!(
            assess_inverse(&[1.], &[f64::INFINITY], 1, 1.),
            Err("non_finite")
        );
        assert_eq!(assess_inverse(&[0.5], &[2.], 1, 0.), Ok((true, 0.)));
    }

    #[test]
    fn rectangular_rank_uses_stored_bits() {
        assert_eq!(exact_rank(&[0., 1., 2., 0., 2., 4.], 2, 3), Ok(1));
        assert_eq!(
            exact_rank(&[0., 0., 1., 1., 1., 1. + f64::EPSILON], 3, 2),
            Ok(2)
        );
        assert_eq!(exact_rank(&[0.; 6], 3, 2), Ok(0));
        assert_eq!(exact_rank(&[f64::from_bits(1)], 1, 1), Ok(1));
        assert_eq!(exact_rank(&[0.; 129], 129, 1), Err("dimension_limit"));
    }

    #[test]
    fn residual_proof_requires_separation_and_invertibility() {
        let mut a = vec![0.; 625];
        for i in 0..25 {
            a[i * 26] = 1.;
        }
        let mut x = a.clone();
        x[0] = 0.75;
        assert_eq!(inverse_bounds(&a, &x, 25, 0.25), Some((true, 0.1875, 0.25)));
        assert_eq!(inverse_bounds(&a, &x, 25, 0.1875), None);
        assert_eq!(
            inverse_bounds(&a, &x, 25, 0.125),
            Some((false, 0.1875, 0.25))
        );
        a[0] = 0.;
        assert_eq!(inverse_bounds(&a, &x, 25, 1.), None);
    }

    #[test]
    fn proportional_reduction_is_exact_in_both_orientations() {
        let mut a = [0.; 50];
        a[..4].copy_from_slice(&[1., -2., -3., 6.]);
        assert_eq!(structural_rank(&a, 25, 2), Some(1));
        a[3] += f64::EPSILON * 4.;
        assert_eq!(structural_rank(&a, 25, 2), Some(2));
        assert_eq!(structural_rank(&[0.; 50], 2, 25), Some(0));
        let mut b = [1.; 50];
        b[25..].fill(3.);
        assert_eq!(structural_rank(&b, 2, 25), Some(1));
    }

    #[test]
    fn original_target_is_independent_of_svd_cutoff() {
        // Original minimizer for a rank-deficient tall matrix, even when
        // the returned candidate discards its only nonzero direction.
        let mut review = AccuracyReview::automatic();
        let a = [1., 1., 2., 2., 0., 0.];
        let b = [2., 4., 3.];
        assert_eq!(review_original_lstsq(&a, &b, &[0., 0.], (3, 2, 1), 1., &mut review),
                   Ok((true, 1.)));
        assert_eq!(review.system_rank(), Some(1));
        assert_eq!(review_original_lstsq(&a, &b, &[0., 0.], (3, 2, 1), 0.99, &mut review),
                   Ok((false, 1.)));
        assert_eq!(review_original_lstsq(&a, &[0.; 3], &[1., 0.], (3, 2, 1), 1., &mut review),
                   Err("zero_reference"));
        // The new budget cannot relax the hard dimension cap.
        assert_eq!(review_original_lstsq(&[1.; 129], &[1.], &[0.; 129], (1, 129, 1),
                                         1., &mut review), Err("dimension_limit"));
        assert_eq!(review_original_lstsq(&[1.; 128*127], &[1.; 127], &[0.; 128],
                                         (127, 128, 1), 1., &mut review), Err("work_budget"));
    }

    #[test]
    fn wide_minimum_norm_handles_inconsistent_rhs_and_skipped_pivots() {
        // First row vanishes. The other two are proportional; the second
        // RHS is orthogonal to range(A) and has zero least-squares solution.
        let a = [0., 0., 0., 0., 1., 1., 0., 0., 2., 2., 0., 0.];
        let b = [5., 1., 0., 2., 5., -1.];
        let mut x = [1., 0., 1., 0., 0., 0., 0., 0.];
        let test = |x: &[f64], r, t| assess_system(&a, &b, x, (3, 4, 2), Some(r), t);
        assert_eq!(test(&x, 1, 0.), Ok((true, 0.)));
        assert_eq!(test(&x, 2, 0.), Err("rank_mismatch"));
        x[7] = 0.5;
        assert_eq!(test(&x, 1, 0.25), Ok((true, 0.25)));
        assert_eq!(test(&x, 1, 0.24), Ok((false, 0.25)));
        assert_eq!(
            assess_system(&[0.; 6], &[1., 2.], &[0.; 3], (2, 3, 1), Some(0), 0.),
            Ok((true, 0.))
        );
    }

    #[test]
    fn wide_full_rank_preserves_scaling_and_zero_reference() {
        for scale in [1., 0.125, 1e100, 1e-100] {
            let a = [scale, 0., scale, 0., scale, 0.];
            let test = |b: &[f64], x: &[f64]| assess_system(&a, b, x, (2, 3, 1), Some(2), 0.);
            assert_eq!(test(&[2. * scale, -scale], &[1., -1., 1.]), Ok((true, 0.)));
            assert_eq!(test(&[0., 0.], &[1., 0., 0.]), Err("zero_reference"));
        }
    }
}
