//! Vertex-centred control volumes for c u_t = (x^m f)_x / x^m + s.
//! The caller supplies values and exact partials with respect to u and u_x.
#[derive(Clone, Copy)]
pub enum Field {
    Capacity,
    Flux,
    Source,
    Left,
    Right,
}

pub struct Mesh {
    pub x: Vec<f64>,
    pub m: usize,
    pub fixed: [bool; 2],
}

impl Mesh {
    pub fn range(&self) -> std::ops::Range<usize> {
        self.fixed[0] as usize..self.x.len() - self.fixed[1] as usize
    }

    // Stable average of x^m on [a,b], including the cell touching the origin.
    fn area(&self, a: f64, b: f64) -> f64 {
        match self.m {
            0 => 1.,
            1 => 0.5 * a + 0.5 * b,
            _ => (a * a + a * b + b * b) / 3.,
        }
    }

    /// Compute either the RHS or its dense row-major Jacobian.
    pub fn assemble(
        &self,
        u: &[f64],
        jac: bool,
        out: &mut [f64],
        mut field: impl FnMut(Field, f64, f64, f64) -> [f64; 3],
    ) -> bool {
        let x = &self.x;
        let last = x.len() - 1;
        let range = self.range();
        let n = range.len();
        out.fill(0.);
        let face = |i: usize| x[i] + 0.5 * (x[i + 1] - x[i]);
        for i in range.clone() {
            let j = i - range.start;
            let l = i.saturating_sub(1);
            let r = (i + 1).min(last);
            let a = if i == 0 { x[i] } else { face(l) };
            let b = if i == last { x[i] } else { face(i) };
            let vol = (b - a) * self.area(a, b);
            if !vol.is_finite() || vol <= 0. {
                return false;
            }
            let mut div = 0.;
            let mut d = [0.; 3];
            for (side, pos, sign) in [(0, a, -1.), (1, b, 1.)] {
                let w = sign * self.area(pos, pos) / vol;
                if w == 0. {
                    continue;
                }
                if (side == 0 && i == 0) || (side == 1 && i == last) {
                    let [f, fu, _] = field(
                        if side == 0 { Field::Left } else { Field::Right },
                        pos,
                        u[i],
                        0.,
                    );
                    div += w * f;
                    d[1] += w * fu;
                } else {
                    let k = i + side - 1;
                    let h = x[k + 1] - x[k];
                    let [f, fu, fp] = field(
                        Field::Flux,
                        pos,
                        0.5 * u[k] + 0.5 * u[k + 1],
                        (u[k + 1] - u[k]) / h,
                    );
                    div += w * f;
                    d[side] += w * (0.5 * fu - fp / h);
                    d[side + 1] += w * (0.5 * fu + fp / h);
                }
            }
            let h = x[r] - x[l];
            let slope = (u[r] - u[l]) / h;
            let [c, cu, cp] = field(Field::Capacity, x[i], u[i], slope);
            let [s, su, sp] = field(Field::Source, x[i], u[i], slope);
            if !c.is_finite() || c <= 0. {
                return false;
            }
            let rhs = (div + s) / c;
            if !rhs.is_finite() {
                return false;
            }
            if jac {
                d[1] += su - rhs * cu;
                let ds = (sp - rhs * cp) / h;
                d[l + 1 - i] -= ds;
                d[r + 1 - i] += ds;
                for k in l..=r {
                    if range.contains(&k) {
                        out[j * n + k - range.start] = d[k + 1 - i] / c;
                    }
                }
            } else {
                out[j] = rhs;
            }
        }
        out.iter().all(|z| z.is_finite())
    }
}
