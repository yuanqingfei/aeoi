//! Mixed-integer linear programming kernel (spec 10.87): branch-and-bound over the existing dense
//! two-phase simplex (`kernels::lp`).  The LP relaxation is solved at every node; fractional
//! integer variables are branched with `x_j <= floor(x_j)` / `x_j >= ceil(x_j)`.  Nodes are explored
//! best-bound, the branching variable is the most fractional (smallest index on ties), and the
//! search stops when the relative gap `(U - L) / (|U| + 1)` is at most `relative_gap_tolerance`.
//! The search is deterministic and does not use cuts or presolve.  If the root LP is unbounded,
//! a feasibility branch-and-bound with objective zero decides between an unbounded MILP and an
//! infeasible MILP: a rational polyhedron with an integer point and an unbounded objective ray is
//! unbounded on the integer points as well.
use super::lp::{self, LpError, LpProblem};
use crate::kernels::sum::neumaier;
use std::cmp::Ordering;
use std::collections::BinaryHeap;

pub struct MilpProblem<'a> {
    pub c: &'a [f64],
    pub a: &'a [Vec<f64>],
    pub b: &'a [f64],
    pub aeq: &'a [Vec<f64>],
    pub beq: &'a [f64],
    pub lb: &'a [f64],
    pub ub: &'a [f64],
    /// zero-based, sorted, non-empty and within `0..c.len()`
    pub intcon: &'a [usize],
}

pub struct MilpOptions {
    pub integer_tolerance: f64,
    pub relative_gap_tolerance: f64,
    pub max_nodes: usize,
    pub max_lp_iterations: usize,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum MilpStatus {
    Optimal,
    NodeLimit,
    TimeLimit,
}

#[derive(Clone, Debug)]
pub struct MilpSolution {
    pub x: Vec<f64>,
    pub fval: f64,
    pub optimal: bool,
    pub relative_gap: f64,
    pub absolute_gap: f64,
    pub nodes: usize,
    pub lp_iterations: usize,
    pub status: MilpStatus,
    pub lower_bound: f64,
    pub upper_bound: f64,
}

#[derive(Debug)]
pub enum MilpError {
    Infeasible,
    Unbounded,
    LpIterationLimit,
    NodeLimitNoIncumbent { nodes: usize, lp_iterations: usize },
    TimeLimitNoIncumbent { nodes: usize, lp_iterations: usize },
    Overflow,
}

#[derive(Clone)]
struct Node {
    lb: Vec<f64>,
    ub: Vec<f64>,
    x: Vec<f64>,
    lower_bound: f64,
    id: usize,
}

impl PartialEq for Node {
    fn eq(&self, other: &Self) -> bool {
        self.id == other.id
    }
}
impl Eq for Node {}
impl PartialOrd for Node {
    fn partial_cmp(&self, other: &Self) -> Option<Ordering> {
        Some(self.cmp(other))
    }
}
impl Ord for Node {
    // BinaryHeap is a max-heap.  Reverse the lower-bound comparison so the smallest lower bound
    // (the most promising node for minimisation) is popped first; smaller id breaks ties.
    fn cmp(&self, other: &Self) -> Ordering {
        other
            .lower_bound
            .total_cmp(&self.lower_bound)
            .then_with(|| other.id.cmp(&self.id))
    }
}

#[derive(Default, Clone, Copy)]
struct Counters {
    nodes: usize,
    lp_iterations: usize,
}

enum NodeLp {
    Infeasible,
    Unbounded,
    Integral { x: Vec<f64>, fval: f64 },
    Fractional { x: Vec<f64>, lower_bound: f64 },
}

enum Feasibility {
    Feasible,
    Infeasible,
}

fn dot(a: &[f64], x: &[f64]) -> f64 {
    neumaier(a.iter().zip(x).map(|(p, q)| p * q))
}

fn is_integral(x: &[f64], intcon: &[usize], tol: f64) -> bool {
    intcon.iter().all(|&j| {
        let v = x[j];
        (v - v.round()).abs() <= tol
    })
}

/// Most-fractional integer variable; ties go to the smallest index (intcon is sorted).
fn branch_var(x: &[f64], intcon: &[usize], tol: f64) -> Option<(usize, f64, f64)> {
    let mut best: Option<(usize, f64, f64, f64)> = None;
    for &j in intcon {
        let v = x[j];
        let frac = v - v.floor();
        let d = frac.min(1.0 - frac);
        if d > tol && best.map(|b| d > b.3).unwrap_or(true) {
            best = Some((j, v.floor(), v.ceil(), d));
        }
    }
    best.map(|(j, lo, hi, _)| (j, lo, hi))
}

fn solve_node(
    p: &MilpProblem,
    c: &[f64],
    lb: &[f64],
    ub: &[f64],
    opts: &MilpOptions,
    counters: &mut Counters,
) -> Result<NodeLp, MilpError> {
    let lp = LpProblem { c, a: p.a, b: p.b, aeq: p.aeq, beq: p.beq, lb, ub };
    let s = match lp::solve(&lp, opts.max_lp_iterations) {
        Ok(s) => s,
        Err(LpError::Infeasible { .. }) => {
            counters.nodes += 1;
            return Ok(NodeLp::Infeasible);
        }
        Err(LpError::Unbounded { .. }) => {
            counters.nodes += 1;
            return Ok(NodeLp::Unbounded);
        }
        Err(LpError::IterationLimit) => {
            counters.nodes += 1;
            return Err(MilpError::LpIterationLimit);
        }
    };
    counters.nodes += 1;
    counters.lp_iterations += s.iterations;
    if s.x.iter().any(|v| !v.is_finite()) || !s.fval.is_finite() {
        return Err(MilpError::Overflow);
    }
    let fval = dot(c, &s.x);
    if !fval.is_finite() {
        return Err(MilpError::Overflow);
    }
    if is_integral(&s.x, p.intcon, opts.integer_tolerance) {
        Ok(NodeLp::Integral { x: s.x, fval })
    } else {
        Ok(NodeLp::Fractional { x: s.x, lower_bound: s.fval })
    }
}

/// Objective-zero branch-and-bound used only when the original root LP is unbounded.  A rational
/// polyhedron with an integer point and an unbounded ray is unbounded on the integer points too.
fn find_feasible(
    p: &MilpProblem,
    opts: &MilpOptions,
    time_exceeded: &dyn Fn() -> bool,
) -> Result<Feasibility, MilpError> {
    let n = p.c.len();
    let zero = vec![0.0; n];
    let mut counters = Counters::default();
    let mut stack: Vec<(Vec<f64>, Vec<f64>)> = vec![(p.lb.to_vec(), p.ub.to_vec())];
    loop {
        let Some((lb, ub)) = stack.pop() else {
            return Ok(Feasibility::Infeasible);
        };
        if time_exceeded() {
            return Err(MilpError::TimeLimitNoIncumbent {
                nodes: counters.nodes,
                lp_iterations: counters.lp_iterations,
            });
        }
        if counters.nodes >= opts.max_nodes {
            return Err(MilpError::NodeLimitNoIncumbent {
                nodes: counters.nodes,
                lp_iterations: counters.lp_iterations,
            });
        }
        match solve_node(p, &zero, &lb, &ub, opts, &mut counters)? {
            NodeLp::Infeasible => {}
            NodeLp::Unbounded => return Err(MilpError::Unbounded),
            NodeLp::Integral { .. } => return Ok(Feasibility::Feasible),
            NodeLp::Fractional { x, .. } => {
                let Some((v, lo, hi)) = branch_var(&x, p.intcon, opts.integer_tolerance) else {
                    return Err(MilpError::Overflow);
                };
                let mut low_ub = ub.clone();
                low_ub[v] = low_ub[v].min(lo);
                let mut high_lb = lb.clone();
                high_lb[v] = high_lb[v].max(hi);
                // Process the low branch first; both are valid subsets of the node.
                if high_lb[v] <= ub[v] {
                    stack.push((high_lb, ub.clone()));
                }
                if low_ub[v] >= lb[v] {
                    stack.push((lb, low_ub));
                }
            }
        }
    }
}

fn optimal_exact(x: Vec<f64>, fval: f64, counters: &Counters) -> MilpSolution {
    MilpSolution {
        x,
        fval,
        optimal: true,
        relative_gap: 0.0,
        absolute_gap: 0.0,
        nodes: counters.nodes,
        lp_iterations: counters.lp_iterations,
        status: MilpStatus::Optimal,
        lower_bound: fval,
        upper_bound: fval,
    }
}

fn gap_solution(
    incumbent: Option<&(Vec<f64>, f64)>,
    lower_bound: f64,
    opts: &MilpOptions,
    counters: &Counters,
) -> Option<MilpSolution> {
    let (x, upper) = incumbent?;
    if !lower_bound.is_finite() {
        return None;
    }
    let abs = (upper - lower_bound).max(0.0);
    let rel = abs / (upper.abs() + 1.0);
    if rel <= opts.relative_gap_tolerance {
        Some(MilpSolution {
            x: x.clone(),
            fval: *upper,
            optimal: true,
            relative_gap: rel,
            absolute_gap: abs,
            nodes: counters.nodes,
            lp_iterations: counters.lp_iterations,
            status: MilpStatus::Optimal,
            lower_bound,
            upper_bound: *upper,
        })
    } else {
        None
    }
}

fn finish_limit(
    incumbent: Option<&(Vec<f64>, f64)>,
    queue_lower: Option<f64>,
    parent_lower: Option<f64>,
    counters: &Counters,
    status: MilpStatus,
) -> Result<MilpSolution, MilpError> {
    if let Some((x, upper)) = incumbent {
        let mut lower = f64::INFINITY;
        if let Some(q) = queue_lower {
            lower = lower.min(q);
        }
        if let Some(p) = parent_lower {
            lower = lower.min(p);
        }
        if !lower.is_finite() {
            lower = *upper;
        }
        let abs = (upper - lower).max(0.0);
        let rel = abs / (upper.abs() + 1.0);
        Ok(MilpSolution {
            x: x.clone(),
            fval: *upper,
            optimal: false,
            relative_gap: rel,
            absolute_gap: abs,
            nodes: counters.nodes,
            lp_iterations: counters.lp_iterations,
            status,
            lower_bound: lower,
            upper_bound: *upper,
        })
    } else {
        match status {
            MilpStatus::NodeLimit => Err(MilpError::NodeLimitNoIncumbent {
                nodes: counters.nodes,
                lp_iterations: counters.lp_iterations,
            }),
            MilpStatus::TimeLimit => Err(MilpError::TimeLimitNoIncumbent {
                nodes: counters.nodes,
                lp_iterations: counters.lp_iterations,
            }),
            MilpStatus::Optimal => Err(MilpError::Overflow),
        }
    }
}

/// Solve the MILP. `time_exceeded` is polled before every LP relaxation; no LP is aborted in its
/// middle, so a single degenerate LP can finish after the deadline.
pub fn solve(
    p: &MilpProblem,
    opts: &MilpOptions,
    time_exceeded: &dyn Fn() -> bool,
) -> Result<MilpSolution, MilpError> {
    // An empty intcon is a plain LP (MATLAB intlinprog accepts it; author 2026-12-16): the root
    // relaxation is then integral and solves the problem, and an unbounded root goes through the
    // zero-objective feasibility search, which succeeds at once.
    if time_exceeded() {
        return Err(MilpError::TimeLimitNoIncumbent { nodes: 0, lp_iterations: 0 });
    }
    if opts.max_nodes == 0 {
        return Err(MilpError::NodeLimitNoIncumbent { nodes: 0, lp_iterations: 0 });
    }
    let mut counters = Counters::default();
    match solve_node(p, p.c, p.lb, p.ub, opts, &mut counters)? {
        NodeLp::Infeasible => return Err(MilpError::Infeasible),
        NodeLp::Unbounded => {
            return match find_feasible(p, opts, time_exceeded)? {
                Feasibility::Feasible => Err(MilpError::Unbounded),
                Feasibility::Infeasible => Err(MilpError::Infeasible),
            };
        }
        NodeLp::Integral { x, fval } => return Ok(optimal_exact(x, fval, &counters)),
        NodeLp::Fractional { x, lower_bound } => {
            let mut heap = BinaryHeap::new();
            heap.push(Node {
                lb: p.lb.to_vec(),
                ub: p.ub.to_vec(),
                x,
                lower_bound,
                id: 0,
            });
            let mut next_id = 1usize;
            let mut incumbent: Option<(Vec<f64>, f64)> = None;
            loop {
                if heap.is_empty() {
                    return match incumbent {
                        Some((x, fval)) => Ok(optimal_exact(x, fval, &counters)),
                        None => Err(MilpError::Infeasible),
                    };
                }
                let qmin = heap.peek().unwrap().lower_bound;
                if let Some(sol) = gap_solution(incumbent.as_ref(), qmin, opts, &counters) {
                    return Ok(sol);
                }
                if time_exceeded() {
                    return finish_limit(
                        incumbent.as_ref(),
                        Some(qmin),
                        None,
                        &counters,
                        MilpStatus::TimeLimit,
                    );
                }
                if counters.nodes >= opts.max_nodes {
                    return finish_limit(
                        incumbent.as_ref(),
                        Some(qmin),
                        None,
                        &counters,
                        MilpStatus::NodeLimit,
                    );
                }
                let node = heap.pop().unwrap();
                let parent_lower = node.lower_bound;
                let Some((v, lo, hi)) = branch_var(&node.x, p.intcon, opts.integer_tolerance) else {
                    return Err(MilpError::Overflow);
                };
                let mut children: Vec<(Vec<f64>, Vec<f64>)> = Vec::with_capacity(2);
                let mut low_ub = node.ub.clone();
                low_ub[v] = low_ub[v].min(lo);
                if low_ub[v] >= node.lb[v] {
                    children.push((node.lb.clone(), low_ub));
                }
                let mut high_lb = node.lb.clone();
                high_lb[v] = high_lb[v].max(hi);
                if high_lb[v] <= node.ub[v] {
                    children.push((high_lb, node.ub.clone()));
                }
                for (lb, ub) in children {
                    if let Some(inc) = incumbent.as_ref() {
                        let q = heap.peek().map(|n| n.lower_bound).unwrap_or(f64::INFINITY);
                        if let Some(sol) =
                            gap_solution(Some(inc), q.min(parent_lower), opts, &counters)
                        {
                            return Ok(sol);
                        }
                    }
                    if time_exceeded() {
                        let q = heap.peek().map(|n| n.lower_bound).unwrap_or(f64::INFINITY);
                        return finish_limit(
                            incumbent.as_ref(),
                            Some(q),
                            Some(parent_lower),
                            &counters,
                            MilpStatus::TimeLimit,
                        );
                    }
                    if counters.nodes >= opts.max_nodes {
                        let q = heap.peek().map(|n| n.lower_bound).unwrap_or(f64::INFINITY);
                        return finish_limit(
                            incumbent.as_ref(),
                            Some(q),
                            Some(parent_lower),
                            &counters,
                            MilpStatus::NodeLimit,
                        );
                    }
                    match solve_node(p, p.c, &lb, &ub, opts, &mut counters)? {
                        NodeLp::Infeasible => {}
                        NodeLp::Unbounded => return Err(MilpError::Unbounded),
                        NodeLp::Integral { x, fval } => {
                            if incumbent.as_ref().map(|(_, u)| fval < *u).unwrap_or(true) {
                                incumbent = Some((x, fval));
                            }
                        }
                        NodeLp::Fractional { x, lower_bound } => {
                            heap.push(Node { lb, ub, x, lower_bound, id: next_id });
                            next_id += 1;
                        }
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn p<'a>(
        c: &'a [f64],
        a: &'a [Vec<f64>],
        b: &'a [f64],
        lb: &'a [f64],
        ub: &'a [f64],
        intcon: &'a [usize],
    ) -> MilpProblem<'a> {
        MilpProblem { c, a, b, aeq: &[], beq: &[], lb, ub, intcon }
    }

    fn opts() -> MilpOptions {
        MilpOptions {
            integer_tolerance: 1e-5,
            relative_gap_tolerance: 1e-4,
            max_nodes: 1000,
            max_lp_iterations: 10000,
        }
    }

    #[test]
    fn mixed_integer_example() {
        // min 8*x1 + x2, x2 integer, x1+2*x2 >= -14, -4*x1-x2 <= -33, 2*x1+x2 <= 20.
        let c = [8.0, 1.0];
        let a = vec![vec![-1.0, -2.0], vec![-4.0, -1.0], vec![2.0, 1.0]];
        let b = [14.0, -33.0, 20.0];
        let lb = [-f64::INFINITY, -f64::INFINITY];
        let ub = [f64::INFINITY, f64::INFINITY];
        let intcon = [1usize];
        let prob = p(&c, &a, &b, &lb, &ub, &intcon);
        let s = solve(&prob, &opts(), &|| false).unwrap();
        assert!(s.optimal);
        assert!((s.fval - 59.0).abs() < 1e-9, "{}", s.fval);
        assert!((s.x[0] - 6.5).abs() < 1e-9);
        assert!((s.x[1] - 7.0).abs() < 1e-9);
    }

    #[test]
    fn max_nodes_limit_with_and_without_incumbent() {
        // root LP: x=(2.5, 0), objective -2.5; branch x <= 2 gives the integer point (2, 0).
        let c = [-1.0, 0.1];
        let a = vec![vec![1.0, 2.0]];
        let b = [2.5];
        let lb = [0.0, 0.0];
        let ub = [10.0, 10.0];
        let intcon = [0usize, 1usize];
        let prob = p(&c, &a, &b, &lb, &ub, &intcon);
        let mut o = opts();
        o.max_nodes = 1;
        assert!(matches!(solve(&prob, &o, &|| false), Err(MilpError::NodeLimitNoIncumbent { .. })));
        o.max_nodes = 2;
        let s = solve(&prob, &o, &|| false).unwrap();
        assert!(!s.optimal);
        assert_eq!(s.status, MilpStatus::NodeLimit);
        assert!((s.fval + 2.0).abs() < 1e-9, "{}", s.fval);
        o.max_nodes = 3;
        let s = solve(&prob, &o, &|| false).unwrap();
        assert!(s.optimal);
        assert!((s.fval + 2.0).abs() < 1e-9);
    }

    #[test]
    fn unbounded_and_infeasible_with_unbounded_relaxation() {
        // min -x2, 2*x1 = 1, x1 integer: LP unbounded, MILP infeasible.
        let c = [0.0, -1.0];
        let a: Vec<Vec<f64>> = vec![];
        let b: Vec<f64> = vec![];
        let lb = [-f64::INFINITY, -f64::INFINITY];
        let ub = [f64::INFINITY, f64::INFINITY];
        let intcon = [0usize];
        let mut prob = p(&c, &a, &b, &lb, &ub, &intcon);
        let aeq = vec![vec![2.0, 0.0]];
        let beq = [1.0];
        prob.aeq = &aeq;
        prob.beq = &beq;
        assert!(matches!(solve(&prob, &opts(), &|| false), Err(MilpError::Infeasible)));
        // With x1 >= 0 and no equality, the integer point (0, any x2) is feasible and the objective
        // is unbounded below.
        let beq2: [f64; 0] = [];
        let aeq2: Vec<Vec<f64>> = vec![];
        let mut prob2 = p(&c, &a, &b, &lb, &ub, &intcon);
        prob2.aeq = &aeq2;
        prob2.beq = &beq2;
        assert!(matches!(solve(&prob2, &opts(), &|| false), Err(MilpError::Unbounded)));
    }

    #[test]
    fn time_limit_is_reported_without_an_incumbent() {
        let c = [-1.0];
        let a = vec![vec![1.0]];
        let b = [0.5];
        let lb = [0.0];
        let ub = [10.0];
        let intcon = [0usize];
        let prob = p(&c, &a, &b, &lb, &ub, &intcon);
        assert!(matches!(
            solve(&prob, &opts(), &|| true),
            Err(MilpError::TimeLimitNoIncumbent { .. })
        ));
    }
}
