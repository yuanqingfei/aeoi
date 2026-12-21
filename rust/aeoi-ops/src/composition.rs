//! Execute field bindings against the current host's registry. No caller-supplied evidence.
use aeoi_core::{jcs::hash_value, matrix, schema::Validator, DynOperator, HostCtx};
use serde_json::{json, Value};

pub fn schema() -> Value {
    serde_json::from_str(include_str!("../../../schemas/composition.schema.json")).unwrap()
}

pub fn result_schema() -> Value {
    serde_json::from_str(include_str!(
        "../../../schemas/composition-result.schema.json"
    ))
    .unwrap()
}

const CLAIMS: [&str; 4] = ["unverified", "unchecked", "spot_checked", "verified"];
fn rank(v: &Value) -> usize {
    CLAIMS.iter().position(|s| v == *s).unwrap_or(0)
}

fn overlaps(a: &str, b: &str) -> bool {
    let parent = |p: &str, q: &str| {
        q.strip_prefix(p)
            .is_some_and(|s| s.is_empty() || s.starts_with('/'))
    };
    parent(a, b) || parent(b, a)
}

fn pointer(s: &str) -> bool {
    s.starts_with('/')
        && s.split('~')
            .skip(1)
            .all(|part| part.starts_with('0') || part.starts_with('1'))
}

// A prescribed constant Dirichlet value is independently checkable without solving the PDE.
// This establishes one scalar only. No assertion is made about adjacent nodes.
fn boundary_proof(src: &Value, path: &str, value: &Value) -> Option<Value> {
    let q = &src["arguments"];
    if src["operator"] != "pde.parabolic.pdepe" {
        return None;
    }
    let idx = path.strip_prefix("/u/data/")?.parse::<usize>().ok()?;
    let nx = q["x"].as_array()?.len();
    let side = match idx % nx {
        0 => "left",
        j if j + 1 == nx => "right",
        _ => return None,
    };
    if q[side]["kind"] != "value" {
        return None;
    }
    let constant = q[side]["expr"].as_str()?.trim().parse::<f64>().ok()?;
    if !constant.is_finite() || value.as_f64()? != constant {
        return None;
    }
    Some(
        json!({"check":"pde_fixed_boundary","coverage":"full","scope":path,
        "basis":format!("/{side}/expr"),"expected":constant,"passed":true}),
    )
}

fn closed_loop(src: &Value, gain: &Value, host: &HostCtx) -> Option<Value> {
    let q = &src["arguments"];
    let read = |v: &Value| {
        // Never dereference a mutable external file again after the operator call.
        if v.get("uri").is_some() {
            return None;
        }
        let arr = matrix::parse_array(v, "", host, false).ok()?;
        matrix::to_real_matrix(&arr, "", &mut vec![], host.max_inline_elements).ok()
    };
    let (a, b, k) = (read(&q["A"])?, read(&q["B"])?, read(gain)?);
    if !a.is_square() || a.nrows() != b.nrows() || a.ncols() != k.ncols() || b.ncols() != k.nrows()
    {
        return None;
    }
    let acl = aeoi_core::kernels::riccati::closed_loop(&a, &b, &k);
    acl.iter()
        .all(|x| x.is_finite())
        .then(|| matrix::dense_real(&acl))
}

fn bind(
    nodes: &[Value],
    target: &str,
    args: &mut Value,
    b: &Value,
    host: &HostCtx,
) -> Result<Value, &'static str> {
    let n = b["source"].as_f64().unwrap() as usize;
    let src = nodes.get(n).ok_or("invalid_source")?;
    let from = b["from"].as_str().unwrap();
    let to = b["to"].as_str().unwrap();
    if !pointer(from) || !pointer(to) {
        return Err("invalid_pointer");
    }
    let env = &src["envelope"];
    let fp = &env["receipt"]["fingerprint"];
    if b.get("expected_result").is_some() && b["expected_result"] != fp["result"] {
        return Err("source_mismatch");
    }
    let evidence = &env["receipt"]["evidence"];
    let v = env["result"]
        .pointer(from)
        .filter(|v| !v.is_null())
        .ok_or("missing_field")?;
    let blocked =
        evidence["unreliable"]
            .as_array()
            .map_or(evidence["claim"] == "unverified", |paths| {
                paths
                    .iter()
                    .any(|p| overlaps(p.as_str().unwrap_or(""), from))
            });
    let mut claim = rank(&src["effective_claim"]);
    let mut proof = Value::Null;
    if b.get("recheck").is_some() {
        proof = boundary_proof(src, from, v).ok_or("recheck_failed")?;
        claim = rank(&src["input_claim"]);
    } else if blocked {
        return Err("unreliable_source");
    }
    let transform = b["transform"].as_str().unwrap_or("copy");
    let mut value = if transform == "lqr_closed_loop" {
        if src["operator"] != "control.design.lqr"
            || from != "/K"
            || target != "control.lti.step"
            || to != "/system/A"
            || args["system"]["kind"] != "ss"
            || args["system"]["ts"].as_f64() != Some(0.)
        {
            return Err("invalid_transform");
        }
        closed_loop(src, v, host).ok_or("invalid_transform")?
    } else {
        v.clone()
    };
    let units = crate::transfer::convert(src, target, args, b, &mut value)?;
    let slot = args
        .pointer_mut(to)
        .filter(|v| v.is_null())
        .ok_or("target_not_placeholder")?;
    *slot = value;
    let fingerprint = json!({"request":fp["request"],"result":fp["result"]});
    let mut edge = json!({"source":n,"operator":src["operator"],"fingerprint":fingerprint,"source_chain":src["chain"],
        "from":from,"to":to,"transform":transform,"claim":evidence["claim"],
        "effective_claim":CLAIMS[claim],"recheck":proof,"value_hash":hash_value(slot)});
    if let Some(units) = units {
        edge["unit_transfer"] = units;
    }
    Ok(edge)
}

pub fn run(reg: &[Box<dyn DynOperator>], host: &HostCtx, plan: &Value) -> Value {
    let mut nodes = Vec::<Value>::new();
    let fail = |nodes: Vec<Value>, code: &str, detail: Value| {
        json!({"format":"aeoi-composition/1",
        "status":"error","error":{"code":code,"step":nodes.len(),"detail":detail},"steps":nodes})
    };
    if let Some((path, why)) = Validator::new(&schema()).violations(plan, 1).first() {
        return fail(nodes, "invalid_plan", json!({"path":path,"reason":why}));
    }
    for step in plan["steps"].as_array().unwrap() {
        let name = step["operator"].as_str().unwrap();
        let Some(op) = reg.iter().find(|op| op.meta().id == name) else {
            return fail(nodes, "unknown_operator", json!(name));
        };
        let mut args = step["arguments"].clone();
        let mut deps = Vec::<Value>::new();
        let mut inherited = 3;
        for b in step["bindings"].as_array().into_iter().flatten() {
            if deps
                .iter()
                .any(|d| overlaps(d["to"].as_str().unwrap(), b["to"].as_str().unwrap()))
            {
                return fail(nodes, "overlapping_targets", b.clone());
            }
            match bind(&nodes, name, &mut args, b, host) {
                Ok(dep) => {
                    inherited = inherited.min(rank(&dep["effective_claim"]));
                    deps.push(dep);
                }
                Err(code) => return fail(nodes, code, b.clone()),
            }
        }
        let env = op.call(&args, host);
        if env["status"] == "error"
            || env["dry_run"] == true
            || env["receipt"]["fingerprint"]["result"].as_str().is_none()
        {
            return fail(
                nodes,
                "step_failed",
                json!({"operator":name,"error":env["error"],"dry_run":env["dry_run"]}),
            );
        }
        let receipt = &env["receipt"];
        let effective = inherited.min(rank(&receipt["evidence"]["claim"]));
        let chain = hash_value(
            &json!({"format":"aeoi-node/1","request":receipt["fingerprint"]["request"],"result":receipt["fingerprint"]["result"],
            "evidence":receipt["evidence"],"dependencies":deps,"effective_claim":CLAIMS[effective]}),
        );
        nodes.push(
            json!({"operator":name,"arguments":args,"envelope":env,"dependencies":deps,
            "input_claim":CLAIMS[inherited],"effective_claim":CLAIMS[effective],"chain":chain}),
        );
    }
    let chain = hash_value(
        &json!({"format":"aeoi-composition/1","steps":nodes.iter().map(|v| &v["chain"]).collect::<Vec<_>>()}),
    );
    if plan.get("expected_chain").is_some() && plan["expected_chain"] != chain {
        return fail(nodes, "chain_mismatch", json!({"actual":chain}));
    }
    json!({"format":"aeoi-composition/1","status":"ok","chain":chain,
        "effective_claim":nodes.last().unwrap()["effective_claim"],"steps":nodes})
}
