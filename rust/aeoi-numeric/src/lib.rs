//! aeoi-numeric — AEOI operators outside control (signal processing, ODEs) and the shared expression
//! language (spec 3.15). Operators here report `aeoi-numeric` as their build (operator.build).

/// Load manifest + I/O schemas of examples/<dir> at compile time.
macro_rules! operator_meta {
    ($dir:literal) => {
        aeoi_core::OperatorMeta::from_json(
            include_str!(concat!("../../../examples/", $dir, "/manifest.json")),
            include_str!(concat!("../../../examples/", $dir, "/input.schema.json")),
            include_str!(concat!("../../../examples/", $dir, "/output.schema.json")),
        )
        .with_crate(env!("CARGO_PKG_NAME"))
    };
}
/// Boilerplate: operator struct with `new()` and `Default`.
macro_rules! operator_struct {
    ($name:ident, $dir:literal) => {
        pub struct $name {
            meta: aeoi_core::OperatorMeta,
        }
        impl $name {
            pub fn new() -> Self {
                $name { meta: operator_meta!($dir) }
            }
        }
        impl Default for $name {
            fn default() -> Self {
                Self::new()
            }
        }
    };
}

pub mod butter;
pub mod decomp;
pub mod deconv;
pub mod eig;
pub mod expm;
pub mod geig;
pub mod fitlm;
pub mod intlinprog;
pub mod expr;
pub mod filter;
pub mod fft;
pub mod interp1;
pub mod linsolve;
pub mod minimize;
pub mod matrix;
pub mod matfun;
pub mod bvp;
pub mod pdepe;
pub mod ode;
pub mod optim;
pub mod polyfit;
pub mod polynomial;
pub mod quad;
pub mod roots;
pub mod subspace;
pub mod schur;
pub mod svd;
pub mod stats;
pub mod lsq;
pub mod zerophase;
pub mod decimate;
pub mod fir1;
pub mod pwelch;
pub mod gradient;
pub mod findpeaks;
pub mod conv;
pub mod tfa;
pub mod stats2;
pub mod quad2;
pub mod pp;
pub mod interp2;
pub mod griddata;
pub mod regress;
pub mod fminunc;
pub mod distfun;
pub mod ttest;
pub mod resample;
pub mod pca;
pub mod residue;
pub mod doseresponse;

use aeoi_core::DynOperator;

/// All operators in this crate.
pub fn registry() -> Vec<Box<dyn DynOperator>> {
    vec![Box::new(fft::Fft::new()), Box::new(ode::OdeIvp::new()), Box::new(linsolve::LinSolve::new()), Box::new(interp1::Interp1::new()), Box::new(polyfit::PolyFit::new()), Box::new(eig::Eig::new()), Box::new(svd::Svd::new()), Box::new(butter::Butter::new()), Box::new(butter::Cheby1::new()), Box::new(butter::Cheby2::new()), Box::new(butter::Ellip::new()), Box::new(filter::Filter::new()), Box::new(roots::Fzero::new()), Box::new(roots::Fsolve::new()), Box::new(optim::Linprog::new()), Box::new(optim::Fmincon::new()), Box::new(optim::Fminsearch::new()), Box::new(quad::Integral::new()), Box::new(quad::Trapz::new()), Box::new(polynomial::PolyVal::new()), Box::new(polynomial::Roots::new()), Box::new(matrix::Inv::new()), Box::new(matrix::Det::new()), Box::new(subspace::Rank::new()), Box::new(subspace::Basis::new()), Box::new(subspace::Pinv::new()), Box::new(subspace::Lstsq::new()), Box::new(expm::Expm::new()), Box::new(schur::Schur::new()), Box::new(subspace::Norm::new()), Box::new(subspace::Cond::new()), Box::new(decomp::Lu::new()), Box::new(decomp::Qr::new()), Box::new(decomp::Chol::new()), Box::new(minimize::Quadprog::new()), Box::new(minimize::Fminbnd::new()), Box::new(zerophase::Filtfilt::new()), Box::new(zerophase::Freqz::new()), Box::new(stats::Moments::new()), Box::new(stats::Quantile::new()), Box::new(lsq::Lsqnonlin::new()), Box::new(lsq::Lsqcurvefit::new()), Box::new(lsq::Lsqlin::new()), Box::new(fir1::Fir1::new()), Box::new(pwelch::Pwelch::new()), Box::new(gradient::Gradient::new()), Box::new(findpeaks::Findpeaks::new()), Box::new(conv::Conv::new()), Box::new(conv::Xcorr::new()), Box::new(tfa::Spectrogram::new()), Box::new(tfa::Hilbert::new()), Box::new(stats2::Cov::new()), Box::new(stats2::Histcounts::new()), Box::new(quad2::Integral2::new()), Box::new(pp::Spline::new()), Box::new(interp2::Interp2::new()), Box::new(griddata::GridData::new()), Box::new(regress::Regress::new()), Box::new(fminunc::Fminunc::new()), Box::new(distfun::DistEval::new()), Box::new(ttest::Ttest::new()), Box::new(resample::Resample::new()), Box::new(decimate::Decimate::new()), Box::new(pca::Pca::new()), Box::new(matfun::Sqrtm::new()), Box::new(matfun::Logm::new()), Box::new(geig::Geig::new()), Box::new(fitlm::Fitlm::new()), Box::new(intlinprog::Intlinprog::new()), Box::new(deconv::Deconv::new()), Box::new(residue::Residue::new()), Box::new(bvp::Bvp::new()), Box::new(pdepe::Pdepe::new()), Box::new(doseresponse::Bmd::new())]
}

/// Look up by operator id or MCP tool name.
pub fn find<'a>(reg: &'a [Box<dyn DynOperator>], id: &str) -> Option<&'a dyn DynOperator> {
    reg.iter().find(|o| o.meta().id == id || o.meta().manifest["mcp"]["tool_name"] == id).map(|b| b.as_ref())
}
