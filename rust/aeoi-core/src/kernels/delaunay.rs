//! Incremental Delaunay on exact dyadic coordinates, with no enclosing triangle.
use crate::error::OpError;
use num_bigint::{BigInt as Z, Sign};
use num_rational::BigRational;
use num_traits::ToPrimitive;
use std::collections::BTreeSet;

type Point = [Z; 2];
type Face = [usize; 3];

// Map all finite coordinates to one integer lattice, including subnormals.
fn exponent(x: f64) -> usize {
    ((x.to_bits() >> 52) as usize & 2047).max(1)
}
fn integer(x: f64, e: usize) -> Z {
    if x == 0.0 {
        return Z::ZERO;
    }
    let bits = x.to_bits();
    let mant = (bits & ((1u64 << 52) - 1)) | (((bits >> 52 & 2047 != 0) as u64) << 52);
    let i = Z::from(mant) << (exponent(x) - e);
    if x < 0. {
        -i
    } else {
        i
    }
}
fn diff(a: &Point, b: &Point) -> Point {
    [&a[0] - &b[0], &a[1] - &b[1]]
}
fn norm2(p: &Point) -> Z {
    &p[0] * &p[0] + &p[1] * &p[1]
}
fn det(a: &Point, b: &Point) -> Z {
    &a[0] * &b[1] - &a[1] * &b[0]
}
fn area(a: &Point, b: &Point, c: &Point) -> Z {
    det(&diff(a, c), &diff(b, c))
}
fn inside(a: &Point, b: &Point, c: &Point, q: &Point) -> bool {
    let (u, v, w) = (diff(a, q), diff(b, q), diff(c, q));
    (norm2(&u) * det(&v, &w) + norm2(&v) * det(&w, &u) + norm2(&w) * det(&u, &v)).sign()
        == Sign::Plus
}
fn toggle(edges: &mut BTreeSet<(usize, usize)>, a: usize, b: usize) {
    if !edges.remove(&(b, a)) {
        edges.insert((a, b));
    }
}

fn triangulate(p: &[Point], check: &dyn Fn() -> Result<(), OpError>) -> Result<Vec<Face>, OpError> {
    let mut order: Vec<_> = (0..p.len()).collect();
    order.sort_by_key(|&i| &p[i]);
    let mut faces = Vec::new();
    // First fan over the initial collinear run.
    let Some(k) =
        (2..order.len()).find(|&k| area(&p[order[0]], &p[order[1]], &p[order[k]]) != Z::ZERO)
    else {
        return Ok(faces);
    };
    for pair in order[..k].windows(2) {
        let (mut a, mut b, c) = (pair[0], pair[1], order[k]);
        if area(&p[a], &p[b], &p[c]).sign() == Sign::Minus {
            std::mem::swap(&mut a, &mut b);
        }
        faces.push([a, b, c]);
    }
    for &i in &order[k + 1..] {
        check()?;
        // Removed faces and visible exterior half-planes form the insertion cavity.
        // Oppositely oriented common edges cancel, including on the old hull.
        let mut hull = BTreeSet::new();
        let mut cavity = BTreeSet::new();
        faces.retain(|&[a, b, c]| {
            let bad = inside(&p[a], &p[b], &p[c], &p[i]);
            for (j, k) in [(a, b), (b, c), (c, a)] {
                toggle(&mut hull, j, k);
                if bad {
                    toggle(&mut cavity, j, k);
                }
            }
            !bad
        });
        for (a, b) in hull {
            if area(&p[a], &p[b], &p[i]).sign() == Sign::Minus {
                toggle(&mut cavity, b, a);
            }
        }
        for (a, b) in cavity {
            faces.push([a, b, i]);
        }
    }
    Ok(faces)
}

pub struct Samples {
    pub values: Vec<Option<f64>>,
    pub bounded: bool,
}

/// Distinct finite samples sorted only internally. None indicates a collinear linear input.
pub fn interpolate(
    points: &[[f64; 2]],
    v: &[f64],
    queries: &[[f64; 2]],
    nearest: bool,
    check: &dyn Fn() -> Result<(), OpError>,
) -> Result<Option<Samples>, OpError> {
    let e = points
        .iter()
        .chain(queries)
        .flatten()
        .filter(|&&x| x != 0.)
        .map(|&x| exponent(x))
        .min()
        .unwrap_or(1);
    let lift = |&[x, y]: &[f64; 2]| [integer(x, e), integer(y, e)];
    let p: Vec<_> = points.iter().map(lift).collect();
    let faces = if nearest {
        vec![]
    } else {
        triangulate(&p, check)?
    };
    if !nearest && faces.is_empty() {
        return Ok(None);
    }
    let mut values = Vec::new();
    let mut bounded = true;
    for q in queries.iter().map(lift) {
        check()?;
        if nearest {
            let (i, _) = p
                .iter()
                .enumerate()
                .min_by_key(|(_, a)| norm2(&diff(a, &q)))
                .unwrap();
            values.push(Some(v[i]));
            continue;
        }
        let mut value = None;
        for &[a, b, c] in &faces {
            let wa = area(&p[b], &p[c], &q);
            if wa.sign() == Sign::Minus {
                continue;
            }
            let wb = area(&p[c], &p[a], &q);
            if wb.sign() == Sign::Minus {
                continue;
            }
            let wc = area(&p[a], &p[b], &q);
            if wc.sign() == Sign::Minus {
                continue;
            }
            // Exact weighted sum avoids intermediate overflow and cancellation.
            let den = (&wa + &wb + &wc) << 1074usize;
            let num = wa * integer(v[a], 1) + wb * integer(v[b], 1) + wc * integer(v[c], 1);
            let z = BigRational::new_raw(num, den).to_f64().unwrap();
            bounded &= z >= v[a].min(v[b]).min(v[c]) && z <= v[a].max(v[b]).max(v[c]);
            value = Some(z);
            break;
        }
        values.push(value);
    }
    Ok(Some(Samples { values, bounded }))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn exact_cocircular_and_extreme_scale() {
        for h in [f64::from_bits(1), 1., f64::MAX / 2.] {
            let p = [[0., 0.], [0., 2. * h], [2. * h, 0.], [2. * h, 2. * h]];
            let s = interpolate(
                &p,
                &[2., -f64::MAX, f64::MAX, 3.],
                &[[h, h]],
                false,
                &|| Ok(()),
            )
            .unwrap()
            .unwrap();
            assert_eq!(s.values, [Some(0.)]);
        }
    }
    #[test]
    fn integer_lattice() {
        let p: Vec<_> = (0..36).map(|i| [Z::from(i % 6), Z::from(i / 6)]).collect();
        let faces = triangulate(&p, &|| Ok(())).unwrap();
        assert_eq!(faces.len(), 50);
        for [i, j, k] in faces {
            assert_eq!(area(&p[i], &p[j], &p[k]), Z::from(1));
            assert!(p.iter().all(|q| !inside(&p[i], &p[j], &p[k], q)));
        }
    }
}
