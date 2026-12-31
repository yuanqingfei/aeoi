# AI Engineering Operator Interface Spec (AEOI) v0.8.0-draft

[简体中文](spec-v0.4.md) · **English** · [Editing both editions](docs/spec-editing.md)

> Status: v0.8.0-draft (draft) · 2026-12-29 · Author: Qingfei Yuan (drafting assistance from Grok Bot, Claude and DeepSeek)
>
> SPDX-License-Identifier: CC-BY-4.0 · © 2026 Qingfei Yuan. The specification text is licensed under CC-BY-4.0 (`LICENSE-CC-BY-4.0`). Code snippets, JSON Schemas and the reference implementation are licensed under MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`).

AEOI defines a verifiable contract for engineering computations over MCP. A single response tells the caller whether execution finished, which numerical checks passed, which fields are unsafe to reuse and how to reproduce the computation. MCP handles tool calls and transport.

**First call.** Start with the [LQR walkthrough](#walkthrough). Read `status` for execution status and `receipt.evidence.claim` for the outcome of the checks. Before passing a field to another step, inspect `receipt.evidence.unreliable` and check [units and dimensions](#sec-3-2).

<a id="reading-paths"></a>

## Reading by task

| Task | Reading path |
|---|---|
| Call an operator | [Choose an operator](#sec-10) → [Prepare inputs](#sec-3) → [Decide whether to use a result](#sec-4) → [Handle errors](#sec-5) |
| Interpret errors and uncertainty | [Result checks](#sec-4-1) → [Five sources of uncertainty](#sec-4-5) → [BMD request](examples/stats.doseresponse.bmd/request.units.json) and [response](examples/stats.doseresponse.bmd/response.units.json) |
| Chain computations and verify provenance | [Plans, evidence and replay](#sec-4-4) → [Closed-loop response example](examples/control.design.lqr/compose.step.json) |
| Implement an operator | [Terminology](#sec-1) → [Checklist](#sec-9-3) → [Manifest](#sec-2) → [Inputs and outputs](#sec-3) → [Reproducibility](#sec-6) |
| Integrate with MCP, a model or a browser | [Tool mapping](#sec-8) → [Function-calling constraints](#sec-3-11) → [Method selection](#sec-3-14) → [Receipts](#sec-4-3) |
| Assess an independent implementation | [Reference data and tolerances](#sec-7) → [Conformance levels](#sec-9-1) → [Conformance suite](#sec-9-4) |
| Build a third-party implementation | [Capability negotiation](#sec-8-6) → [Third-party SDK](sdk/python/README.md) → [Checklist](#sec-9-3) → [Conformance suite](#sec-9-4) |
| Test a model binding | [Binding contract](#sec-8-4) → [CF-12 offline checks and live model evaluation](conformance/binding/README.md) |
| Find project information | [Reference implementation](#sec-11) · [Open questions and plans](#sec-12) · [Changelog](#sec-13) · [File index](#files) |

<a id="scope"></a>

## Versions and scope

| Component | Where to look | Purpose |
|---|---|---|
| Specification draft | Document title | Identifies the rules in this revision. Clauses may change during v0.x |
| Wire protocol | `spec: "aeoi/0.4"` and schema `$id` | Negotiates message structure. The [built edition](spec-v0.4.en.md) uses the wire version in its filename. **It rises only for an incompatible change to the message structure** (§9.2 G-7), independently of the draft number: units, uncertainty, composition, method selection and capability negotiation were all added as optional since v0.5, a caller that knows only `aeoi/0.4` still works, and the identifier therefore stays `aeoi/0.4` |
| Operator contract | Manifest `id` and `version` | Identifies semantics and contributes to the request fingerprint. See §4.3 R-3 and §9.2 |
| Reference data | `operator_version` in golden files | Records the version at generation time. See §7.1 V-3a for reuse across versions |
| Conformance suite | `suite_version` and `suite_hash` in the report | Identifies the test data, rules and schemas. See §9.4 CF-11a |

**Scope.** Chapters 0–9 define the common contract. The [profiles](profiles/) indexed in Chapter 10 define operator semantics. The shared [schemas](schemas/) and per-operator [I/O schemas](examples/) define message structure. [§12.3 TG-1 and TG-2](#sec-12-3) govern how this project maps target functions to operators. The reference implementation, roadmap, history and walkthroughs are informative. Record any discrepancy between an implementation and a clause and check it against the applicable contract.

Both editions share clause identifiers, operator contracts and machine-readable files. Chapter 10 provides a bilingual index. The linked operator profiles and project notes are primarily in Chinese. When reporting a discrepancy, cite the section and clause in both editions.

**Citations.** Cite both the section and clause across sections. For example, [§3.3 R-1](#sec-3-3) governs input ranges, [§3.10 R-1](#sec-3-10) governs multiple outputs and [§4.3 R-1](#sec-4-3) defines the static part of the receipt. A short identifier suffices within a section. Use the same convention for operator clauses, such as [§10.17 FT-3](profiles/10.17-fft.md).

<a id="sec-0"></a>

## 0. Conventions

- Interpret MUST / MUST NOT / SHOULD / SHOULD NOT / MAY as defined in RFC 2119 and RFC 8174.
- All JSON Schemas use Draft 2020-12. See `schemas/` for the complete schemas. A typical `$id` is `aeoi://schemas/common/0.4`.
- The `spec` identifier is `aeoi/0.4` (`aeoi/0.3` in v0.3.x).
- **Clean-room development (normative).** Operator implementations MUST rely exclusively on public literature, textbooks, standards and code compatible with open-source licensing. Implementers MUST NOT decompile, disassemble, read or copy implementation code, `.p` files, binaries or unpublished documentation from MATLAB or other closed-source software. MATLAB may serve only as a black-box reference through its public API. Every manifest MUST include `provenance.clean_room.declared = true`.
- **Relationship to MATLAB.** AEOI uses familiar public Control System Toolbox names such as `series`, `feedback`, `margin`, `stepinfo`, `pade` and `loopsens` for discoverability. The specification defines the operators and their equations independently. The scripts in `matlab/` allow third parties with a MATLAB license to generate comparison data.
- **Sources of numerical examples.** The Rust reference implementation generates the example responses in Chapter 10 (`profiles/`) via `scripts/regen_examples.py`. Reference comparisons use open-source implementations including python-control, SciPy, NumPy and mpmath. See §7.1 for the provenance of each dataset. The examples contain no MATLAB output. Values in `timing` describe the machine that ran the example.

> ### ⚠ Memory order (MUST, a common silent failure)
>
> **Flatten every dense array in row-major (C) order.** For a matrix of `shape [m,n]`, `data[i·n + j] = A(i,j)`.
> **MATLAB and Fortran use column-major order.** MATLAB's `A(:)` and `reshape(A,1,[])` both read columns first. For a nonsymmetric square matrix, the receiver silently sees Aᵀ. Neither a schema check nor a shape check detects the error.
>
> - MATLAB producers MUST transpose before flattening with `data = reshape(A.', 1, [])`. For N dimensions use `reshape(permute(X, ndims(X):-1:1), 1, [])`.
> - NumPy producers MUST use `A.ravel(order="C")` or flatten `A.tolist()` by rows. Fortran-order arrays (`A.flags.f_contiguous`) MUST first pass through `np.ascontiguousarray`.
> - Binary encodings (`data_b64` and `MatrixRef`) also use row-major order. The `order` field MUST be `"C"`. `"F"` is invalid.
> - For every operator accepting matrices or state-space inputs, parity tests MUST include a **nonsymmetric matrix** (case family `memory_order_nonsymmetric`) and MUST assert that flattening it in column-major order produces a deviation far beyond tolerance. In v0.3 the deviations for 12 operators were 4.3×10⁸ to 1.0×10¹³ times the tolerance. For `margin`, the crossover set changed. For the MIMO `place` case, detection required recomputing eig(A − BK) with the reference inputs (V-5a). Symmetric matrices such as Q = I cannot expose this defect. Operators without matrix inputs (e.g. `control.design.pid` and `control.lti.pade` in v0.3.5) MUST document `memory_order_nonsymmetric: not_applicable` and the reason in parity.yaml.
> - Generators SHOULD round-trip each matrix. See `aeoi_dense_check` in `matlab/gen_golden_bode.m`.

<a id="sec-1"></a>

## 1. Architecture and terminology

```
Agent → MCP server (JSON-RPC over stdio) ─┐
LLM function-calling binding ──────────────┤
Browser (WebAssembly) ────────────────────┼→ Registry → Operator → Result envelope
CLI and other language bindings ──────────┘             validate → execute
```

All entry points share the same manifests, schemas, envelopes, receipts and error codes. See [Chapter 11](#sec-11) for the Rust implementation.

| Term | Meaning |
|---|---|
| Operator | A pure engineering computation such as `control.lti.bode` |
| Manifest | A machine-readable description of an operator (Chapter 2) |
| Result envelope | The common response structure for every call (Chapter 4) |
| Result receipt | Records the method, assumptions, fingerprints and evidence from checks. See [§4.3](#sec-4-3) |
| Trust metadata | Convergence, residuals, conditioning, error estimates and accuracy level |
| Golden file | A request, expected result or error, and provenance of the reference data (§7.1 V-1) |
| Verification credential | A parity test record and accuracy level for one operator version (Chapter 7) |
| Data root | The only directory the host allows `file://` references to read from (§§3.6 and 3.8) |

<a id="walkthrough"></a>

### Walkthrough of a single call

For continuous-time LQR, the caller supplies system matrices A and B and weights Q and R to obtain the control law u = −Kx. All links below use the same [operator contract](profiles/10.03-lqr.md).

1. Read the [manifest](examples/control.design.lqr/manifest.json) for the operator, version, input limits and postconditions. In the [request](examples/control.design.lqr/request.json), A has `shape=[2,2]` and `data=[0,1,0,0]`. The rows are [0,1] and [0,0].
2. In the [success envelope](examples/control.design.lqr/response.success.json), inspect `status` and `dry_run`, then `receipt.evidence` and `trust.checks`, before reading `result.K`. The `verified` claim covers only the declared checks.
3. For the [unstabilizable system](examples/control.design.lqr/request.error.json), the [error envelope](examples/control.design.lqr/response.error.json) reports `E.DOMAIN.NOT_STABILIZABLE`. Changing Q or R cannot restore stabilizability. A change to B affects the actuator configuration and requires prior user confirmation under §5.2 X-6.

4. For a closed-loop response, open the [composition plan](examples/control.design.lqr/compose.step.json). Check the dependencies and `effective_claim` under [§4.4](#sec-4-4) before reading the step response.

<a id="sec-2"></a>

## 2. Operator Manifest

<a id="sec-2-1"></a>

### 2.1 Rules

- M-1 Every operator MUST ship with a manifest conforming to `schemas/manifest.schema.json`. The MCP server MUST expose it with schemas inlined at `aeoi://operators/{id}/{version}/manifest`.
- M-2 The `id` MUST be a lowercase dotted namespace such as `domain.subdomain.name` (2–4 dots), e.g. `control.lti.bode` or `control.design.lqr`. The semantics of a published `id` MUST NOT change within a major version. A semantic change requires a new `id` or major version.
- M-3 The `version` MUST follow SemVer 2.0. See §9.2 for breaking changes.
- M-4 The manifest's `applicability.preconditions` MUST list all mathematical preconditions, such as “R is symmetric positive definite.” For each machine-checkable precondition, `validate()` MUST check it and return the corresponding `E.VALIDATION.*` or `E.DOMAIN.*` on violation.
- M-5 The `provenance.references` array MUST contain at least one verifiable public reference. Papers SHOULD include a DOI. The `provenance.algorithm` field MUST describe the actual algorithm in one sentence. Naming a library alone is insufficient.
- M-6 The `backend` object MUST specify the library, routine, version, `binding` (`native` | `ffi`) and SPDX license. For `binding`, use `native` when the numerical code uses the implementation language in the same process, including pure Rust, pure Python and elementwise NumPy operations. Use `ffi` for numerical kernels compiled from another language, such as LAPACK or FFTW. In pure Rust, set `binding: "native"` and name the implementing function in `routine`, e.g. `lqr::solve_care`. The license MUST permit the platform's distribution model.
- M-7 The `determinism` field MUST take one of the following values.

| Value | Guarantee | When applicable |
|---|---|---|
| `bitwise` | Same build and input yield bit-identical output on any machine | No runtime CPU dispatch |
| `platform_bitwise` | Bit-identical for the same build and platform. Across platforms, the tolerance class applies | Kernels relying on SIMD/FMA or runtime CPU dispatch |
| `tolerance` | Even on the same platform, repeated runs agree only within the tolerance class | Explain why (e.g. parallel reductions). L3 requires review |
| `seeded` | Providing `seed` gives the `bitwise` guarantee | Randomized algorithms |

  A platform comprises the target triple (`reproducibility.platform`), detected CPU features (`reproducibility.cpu_features`) and the math library and version used for transcendental functions (`reproducibility.libm` since v0.4, e.g. `glibc 2.39`). WebAssembly (`wasm32-unknown-unknown`) reports `wasm32-unknown` in `platform`. It uses Rust `libm` and matrix kernels without AVX/FMA. Native builds may use different libraries and kernels, so `platform_bitwise` gives no cross-platform guarantee (§8.5). A `bitwise` implementation MUST produce identical bits on WebAssembly and native targets (M-7a). Since v0.4.27 all reference operators declare `bitwise`. They compile in `rust-libm` (`reproducibility.libm` is `rust-libm 0.2.16`) and use the generic kernel in the vendored `matrixmultiply` without runtime CPU dispatch. The release pipeline runs all golden cases on binaries built for each supported platform and compares WebAssembly with native output bit for bit.

- M-7a **Requirements for `bitwise`.** Transcendental functions MUST come from a math library compiled into the build. Record its name and version in `reproducibility.libm` and `build`. They MUST NOT come from the runtime system library and MUST NOT be evaluated by the build machine's C library during constant folding. Implementations MUST NOT select kernels by detecting CPU features at runtime. Evidence requires identical `output_hash` values for every golden case using binaries built on each supported platform. System math libraries round differently and upgrades affect results. In v0.4, glibc 2.31 and 2.39 differed by 1–2 ulp.
- M-7b **Determinism in profiles** (v0.4.35, fourth independent implementation round, PY-80). A profile's `bitwise` or `platform_bitwise` designation describes the reference implementation and its rationale. Each implementation determines its own level under M-7a. Implementations using the system math library for transcendental functions MUST declare `platform_bitwise` even if the profile says `bitwise`. An operator using only + − × / and correctly rounded sqrt can declare `bitwise`. The profile prescribes `tolerance_class`. The manifest MUST agree with both the profile and parity.yaml (the filtfilt example once specified T1 despite a T2 profile, PY-81).
- M-8 The `tolerance_class` field MUST use a value from §7.2.
- M-9 **Sparse support.** The manifest MUST include `sparse_support` keyed by input JSON Pointer with values of the form `{"policy": "native" | "densify" | "reject", "max_dense_elements": <int>}`. Unlisted matrix fields default to `reject`. For `densify` the operator MUST return `W.PERFORMANCE.SPARSE_DENSIFIED`. If the dense element count exceeds `max_dense_elements` it MUST return `E.RESOURCE.INPUT_TOO_LARGE`.
- M-10 **Encodings and limits.** The manifest MUST include `encodings {input: [...], output: [...]}` (values `json`, `b64` and `ref`) and operator-specific `limits` such as `max_grid_points` and `max_states`. Limit checks MUST finish before the main computation begins.
- M-11 **Method registration.** Existing `receipt` fields (§4.3 R-1) describe the `default` method. Additional methods for the same operator go in the optional `receipt.alternatives[]` (§3.14 MS-1). Without `alternatives` the operator has one method and retains v0.3 manifest semantics and behavior.

<a id="sec-2-2"></a>

### 2.2 Reading a manifest

Start with the [full LQR manifest](examples/control.design.lqr/manifest.json). Identify the contract by `id`, `version` and `spec`. Use `input_schema`, `limits` and `encodings` to decide whether the request can run. Interpret the result with `output_schema` and verify the postconditions listed in `receipt`. Reproduction and acceptance checks also require `determinism`, `backend` and `tolerance_class`.

<a id="sec-3"></a>

## 3. Typed inputs and outputs with physical meaning

| Task | Relevant clauses |
|---|---|
| Represent data | [Types](#sec-3-1) · [Units](#sec-3-2) · [Ranges and nonfinite values](#sec-3-3) · [Common schema](#sec-3-9) |
| Transfer and replay | [Memory order](#sec-3-4) · [Sparse matrices](#sec-3-5) · [Large matrices](#sec-3-6) · [Hashing](#sec-3-7) · [Security](#sec-3-8) |
| Interpret results and call options | [Multiple outputs and system conventions](#sec-3-10) · [Model calls](#sec-3-11) · [Method selection](#sec-3-14) · [Expressions](#sec-3-15) |
| Compose control systems | [Cross-call use and approximation](#sec-3-12) · [Loops and handles](#sec-3-13) |

<a id="sec-3-1"></a>

### 3.1 Data types

| Type | Encoding | Notes |
|---|---|---|
| Real scalar | JSON number or `{"dtype":"f64","value":x}` | IEEE 754 binary64 |
| Complex number | `[re, im]` | Strings such as `"1+2i"` are invalid |
| Dense array (inline JSON) | `{"dtype","shape","data"}` | `data` is a one-dimensional array flattened in **row-major (C order)** layout |
| Dense array (inline binary) | `{"dtype","shape","order":"C","byte_order":"little","data_b64","sha256"}` | 3.6 |
| Dense array (external reference) | `{"dtype","shape","order","byte_order","encoding":"raw","uri","sha256","byte_length"}` | 3.6 |
| Sparse matrix | `format` is `csr` or `csc`, with `dtype`, `shape`, `indptr`, `indices`, `data` | 3.5 |
| Physical quantity | `{"unit": "<UCUM>", "value": <scalar or array>}` | See 3.2 |
| Polynomial | Array of real coefficients in **descending powers** | `[1, 1.2, 4]` = s² + 1.2s + 4 |
| LTI system | `kind` is `tf`, `ss` or `zpk`. See §3.10 for time conventions | `ts=0` means continuous time and `ts>0` discrete time. `ts` is required. `time_unit` defaults to `"s"`, the only value in v0.4. Returned systems always include both fields (§3.10 R-5) |

In `schemas/common.schema.json`, `Matrix` = `oneOf [DenseMatrix, DenseMatrixB64, MatrixRef, SparseMatrix]`. Required fields (`data` / `data_b64` / `uri` / `format`) distinguish the four mutually exclusive branches. When diagnosing a oneOf failure under F-3, implementations MUST select the branch using these distinguishing required fields and MUST NOT use string constants present in only some branches (such as `order` in DenseMatrixB64 / MatrixRef) as discriminators. If `data` in a `{dtype, shape, data}` matrix is not a flat one-dimensional array, implementations MUST report the shape problem in `data` (F-4 permits a lossless flattening patch) and MUST NOT report a missing `order`.

Rules
- T-1 Matrices MUST use one of the canonical forms above. Bindings MAY accept nested arrays such as `[[1,2],[3,4]]` for convenience but MUST normalize them before validation. Only canonical content enters the hash (3.7). Flat data with a shape represents empty matrices (e.g. `shape:[0,3]`) and higher-dimensional arrays unambiguously and matches Rust/NumPy memory layouts.
- T-2 `dtype` takes `f64`, `c128`, `i64` or `bool`. The current protocol does not support f32 inputs. Complex elements MUST have the form `[re, im]`.
- T-3 The element count MUST equal the product of the dimensions in `shape`. For inline data, check `data.length`. For binary data, the decoded byte count equals the element count times the bytes per element. Return `E.VALIDATION.SHAPE` for violations and `E.VALIDATION.DTYPE` when `dtype` conflicts with operator requirements.
- T-4 When using an FFI to a column-major Fortran library, transposition MUST occur in the backend wrapper and MUST have a round-trip unit test. See also the memory order rule in Chapter 0.
- T-5 For LTI systems, `tf` supports SISO (one-dimensional `num`/`den` polynomials) and MIMO (two-dimensional arrays of polynomials). Complex zeros and poles in `zpk` MUST occur in conjugate pairs, otherwise return `E.VALIDATION.NOT_CONJUGATE`. The test, specified in v0.4.21 (PY-35), uses τ = 1e-12·max(1, |c|) for each value c. Treat values with |Im c| ≤ τ as real, requiring no partner. Each remaining value MUST have an unused partner w with |w − c̄| ≤ τ, matched one-to-one. Dimensions distinguish SISO and MIMO. Treat 1×1 nested `num`/`den` arrays as SISO and return them in one-dimensional form (PY-36). The schema types tf/zpk coefficients, zeros and poles as `number`, so nonfinite values fail with `E.VALIDATION.SCHEMA`. An ss `Matrix` allows strings such as `"NaN"`, so §3.3 R-2 returns `E.VALIDATION.NON_FINITE` (PY-34 deliberately distinguishes the codes, with the same remedy). The dimensions of `A,B,C,D` in `ss` MUST be consistent. Internal conversions (e.g. tf→ss) MUST identify the realization in trust. In v0.2 this is controllable canonical form following SciPy `tf2ss`, with block-diagonal per-channel realizations for MIMO tf.
- T-6 **Leading polynomial zeros.** Implementations MUST strip leading zeros and return `W.VALIDATION.LEADING_ZEROS_STRIPPED`. v0.1 treated them as errors, but they often arise in numerical computations and errors hinder agents. An all-zero denominator returns `E.VALIDATION.ZERO_DENOMINATOR`.

<a id="sec-3-2"></a>

### 3.2 Units

- U-1 Unit strings MUST use **case-sensitive UCUM codes (c/s)** such as `s`, `ms`, `rad`, `rad/s`, `Hz`, `deg`, `m`, `N`, `N.m`, `kg.m2`, `%` and `1` (dimensionless).
- U-2 This specification registers `dB` as an extension for amplitude ratios, defined as `20·log10(|x|)`. Power ratios MUST use `dB[pow]`.
- U-3 The schema MUST declare permitted units (`enum`) for each physical input. Operators MAY accept multiple units (e.g. `rad/s` and `Hz`) and convert internally. Outputs MUST use canonical units and include `unit`. For example, `bode` accepts `Hz` and returns `w` in `rad/s`.
- U-4 Implementations MUST reject physical quantities missing `unit` (schema-level `required`). Never assume SI silently.
- U-5 In v0.2, the LTI system time base `time_unit` is fixed at `s`.

U-3 and U-4 apply to explicit Quantity values. Interfaces retaining bare numbers and results with per-channel units follow U-6 and U-7.

- U-6 **Explicit unit declarations.** Omitting optional `units` preserves the legacy format for interfaces that accepted bare numbers. Undeclared physical scales are unknown. When units are declared, implementations MUST distinguish `1` (dimensionless) from `unknown` (a marker outside UCUM) and accept the case-sensitive subset of the [registry](schemas/units.json) for each field. Unknown units preclude automatic conversion. Direct calls interpret coordinates, expressions, coefficients, tolerances and initial values on the caller's scales without changing solver coordinates. Existing explicit Quantity values still follow U-3 and U-4.
- U-7 **Per-channel declarations.** When units are declared, inputs MUST include all keys the operator requires. Channel arrays match the corresponding matrix axes in length and order. Results echo the declaration in `result.units`. Units enter both input and output fingerprints. The reference implementation validates declarations and shapes only. It cannot infer physical quantities from arbitrary models or expressions.

- U-8 **Cross-operator conversion.** When either endpoint declares units, copy MUST obtain units from the source and target field semantics and scale each value only within the same conversion group by the source factor divided by the target factor. Factors refer to each group's internal base. Stop for unknown units, incompatible dimensions or semantic groups, unregistered fields, nonnumeric values, overflow or nonzero values underflowing to zero. Binding to /units or its descendants is prohibited. If neither endpoint declares units, use the legacy binding in §4.4 without unit inference.

For example, unknown units return `unit_unknown`, incompatible conversion groups return `unit_mismatch` and unregistered fields return `unit_unsupported`.
- U-9 **State transformation.** With explicit units, lqr_closed_loop MUST check state channel by channel. Let D have the source-to-target state conversion factors on its diagonal. Pass D(A−BK)D⁻¹. The caller ensures state order and supplies target B, C and D in target coordinates. Continuous-time control uses seconds.

<a id="sec-3-3"></a>

### 3.3 Ranges and NaN/Inf

- R-1 Range constraints (positivity, intervals, integers) MUST appear in JSON Schema. `validate()` checks cross-field constraints (`min < max`, `w < π/ts`, strictly increasing frequencies) and reports `E.VALIDATION.RANGE` / `E.VALIDATION.GRID` / `E.DOMAIN.ABOVE_NYQUIST`.
- R-2 JSON cannot represent NaN/Inf. Use the canonical strings `"NaN"`, `"Inf"` and `"-Inf"` only where the schema explicitly allows them. **Inputs reject nonfinite values by default** (`E.VALIDATION.NON_FINITE`), including NaN/Inf in binary encodings. Exceptions in 10.59 SM-2 and 10.60 QQ-2 allow these strings in `x` for `stats.describe.moments` and `stats.describe.quantile` to represent missing or infinite observations. With the default `nanflag = "includenan"`, a slice containing NaN yields `"NaN"`. Other operators still reject nonfinite inputs by default.
- R-2a **Validation order** (v0.4.25, second implementation PY-66). For simultaneous violations, implementations SHOULD report the first in this order: schema → encoding and dtype → nonfinite values → shape → semantic constraints (symmetry, etc.) → mathematical infeasibility (`DOMAIN`). Each golden error case violates only one rule, so conformance tests do not depend on this order. Making it a MUST requires checking all operators first.
- R-3 Nonfinite output values MUST use the R-2 encoding and SHOULD carry a warning explaining their meaning. For example, a frequency exactly at a transfer-function zero yields `-Inf` dB with `W.NUMERICAL.ZERO_ON_GRID`.
- R-4 All input objects MUST set `additionalProperties: false` so agents immediately receive an error for misspelled parameters.

<a id="sec-3-4"></a>

### 3.4 Memory order (MUST)

The highlighted rule in Chapter 0 also applies here.
- O-1 In an N-dimensional row-major array, the last dimension varies fastest. For `shape [d0,d1,d2]`, `data[(i·d1 + j)·d2 + k] = X(i,j,k)`. For example, the `bode` output `magnitude` has `shape` equal to `[ny, nu, nw]`, with frequency varying fastest.
- O-2 In MATLAB, flatten an `[ny,nu,nw]` array with `reshape(permute(X,[3 2 1]),1,[])`.
- O-3 Implementations SHOULD mention memory order in error hints. For example, in v0.2 the `agent_hint` for `E.DOMAIN.NOT_STABILIZABLE` reminds callers to check row-major order. Transposition mistakes often cause unexpected results such as lack of stabilizability or instability.

<a id="sec-3-5"></a>

### 3.5 Sparse matrices

```json
{ "format": "csr", "dtype": "f64", "shape": [3, 3],
  "indptr": [0, 2, 3, 4], "indices": [0, 2, 1, 2], "data": [4.0, -1.0, 2.0, 5.0],
  "duplicates": "error", "structure": "general" }
```

- S-1 `format` ∈ `csr` | `csc`. In CSR, `indptr` has length m+1 and `indices[indptr[i]..indptr[i+1]]` gives the column indices of the nonzeros in row i. CSC works analogously by column.
- S-2 All structural validation failures return `E.VALIDATION.SPARSE_STRUCTURE` with the location in `details`. Require `indptr[0] = 0`, nondecreasing pointers and `indptr[last] = nnz = len(indices) = len(data)`. Indices MUST lie in `[0, n)` (CSR) or `[0, m)` (CSC). Within each row (column), indices MUST be sorted in **strictly increasing** order.
- S-3 `duplicates` defaults to `"error"` (a repeated position is an error). With `"sum"`, add entries at duplicate positions as in SciPy/MATLAB `sparse()`. Indices still need to be sorted.
- S-4 Explicit zeros MAY occur. They count toward nnz without changing the numerical value.
- S-5 The manifest's `sparse_support` (M-9) determines how the operator handles the matrix. `native` uses it directly. `densify` converts it to dense form and returns a warning. `reject` returns `E.VALIDATION.DTYPE` with a densification patch in remediation.
- S-6 `structure` (`general`/`symmetric`/…) is only a declaration. Operators MUST NOT use it to skip validation. For example, `lqr` still checks Q for symmetry.

<a id="sec-3-6"></a>

### 3.6 Large matrix transfer

| Encoding | Fields | Recommended size (SHOULD) |
|---|---|---|
| Inline `json` | `data` | ≤ 10⁴ elements |
| Inline binary `b64` | `data_b64` + `sha256` | 10⁴ – 10⁶ elements (up to about 8 MB of raw data) |
| External reference `ref` | `uri` + `sha256` + `byte_length` | > 10⁶ elements or > 16 MB |

- L-1 Binary layout uses 8-byte **little-endian** f64/i64 values, two interleaved f64 values (re, im) for c128 and 1 byte (0/1) for bool. Store elements in row-major order. `order` MUST be `"C"` and `byte_order` MUST be `"little"`. v0.2 permits only this combination to limit the choices agents need to manage.
- L-2 `data_b64` is padded base64 with the standard RFC 4648 alphabet. `sha256` = `"sha256:" + hex(SHA-256(decoded raw bytes))`. The server MUST verify the digest and return `E.VALIDATION.DIGEST_MISMATCH` on mismatch.
- L-3 For `MatrixRef.uri`, v0.2 servers resolve only `file://` URIs. Paths MUST reside under the host-configured data root. Other schemes (including `http(s)`) return `E.VALIDATION.REF_UNSUPPORTED`, and paths outside the root return `E.VALIDATION.REF_FORBIDDEN`. `byte_length` MUST equal both the actual file length and the length derived from dtype×shape.
- L-4 MCP resources flow from server to client. Clients cannot upload large inputs via MCP resources, so v0.2 uses `b64` and `file://` on a shared filesystem. HTTP(S) and object storage references were deferred to v0.3 pending SSRF protection and a credential model.
- L-5 For output, `exec.output_encoding` ∈ `json` (default) | `b64`. With `b64`, replace each dense result array with `DenseMatrixB64` (including `sha256`), leaving scalars and small structures intact. `output_hash` is encoding-independent (3.7).
- L-6 Server limits default to ≤ 64 MiB decoded per array and ≤ 10⁶ elements per inline JSON array in the reference implementation. Hosts can adjust these limits. Exceeding them returns `E.RESOURCE.INPUT_TOO_LARGE` with remediation suggesting `ref`.

<a id="sec-3-7"></a>

### 3.7 Encoding-independent hashing

- H-1 Before computing `input_hash`, implementations MUST replace each array with `{"$array": {"dtype","shape","sparse": bool, "sha256"}}`. For dense arrays, `sha256` is the SHA-256 of the raw row-major little-endian buffer (the same value as `sha256` in L-2). Thus the same matrix supplied as `json`, `b64` or `ref` has identical `input_hash` values, as tested in the reference implementation. During the same preprocessing step, implementations MUST fill missing fields from the `default` values in the operator input schema's top-level `properties`. This applies only at the top level, preserves explicit request values and has the same scope as 9.4 CF-2. This version does not fill nested defaults. Omitting a defaulted top-level field and explicitly supplying its default therefore yield identical `input_hash` and `fingerprint.request` (4.3 R-3). `exec` is excluded from the hash (P-2) and can be removed before or after filling defaults. Filling is unconditional. If a default does not apply in the requested mode, a valid request cannot explicitly supply it because F-8 would reject it. Conflicting requests receive no receipt, preventing fingerprint collisions with valid requests.
- H-2 Sparse array digests use canonical CSR form (`indptr/indices/data` after sorting and merging duplicates), with `sparse: true`. **Sparse and dense representations of the same matrix have different `input_hash` values.** This is deliberate in v0.2 to avoid densifying large sparse matrices for hashing.
- H-3 Purely declarative fields such as `structure` and `duplicates` do not enter the array digest.

<a id="sec-3-8"></a>

### 3.8 Security considerations

- SEC-1 When resolving `file://`, implementations MUST canonicalize paths (resolve `..` and symbolic links with `canonicalize`) before checking containment within the data root. They MUST NOT rely solely on string prefix comparisons.
- SEC-2 Implementations MUST check declared sizes (`byte_length` and the product of `shape` dimensions times bytes per element) against limits before reading or decoding to prevent memory exhaustion. Check the actual length again after reading.
- SEC-3 Implementations MUST verify `sha256` before using data and MUST NOT return any computation based on data with a mismatched digest.
- SEC-4 Without a configured data root, servers MUST reject all `ref` inputs. Hosts SHOULD use a separate data root per session.
- SEC-5 Implementations MUST NOT follow network URIs such as `http(s)`, `ftp` or `smb` (SSRF). Error messages MUST NOT reveal file contents or details of file existence outside the data root.
- SEC-6 The product of `shape` dimensions MUST use checked integer arithmetic to detect overflow.

<a id="sec-3-9"></a>

### 3.9 Common type schema (excerpt, full version in `schemas/common.schema.json`)

```json
"DenseMatrix": {
  "type": "object", "additionalProperties": false, "required": ["dtype", "shape", "data"],
  "description": "Flatten in row-major (C order). MATLAB uses column-major order, so transpose before flattening.",
  "properties": {
    "dtype": { "enum": ["f64", "c128", "i64", "bool"] },
    "shape": { "type": "array", "items": { "type": "integer", "minimum": 0 }, "minItems": 1, "maxItems": 8 },
    "data":  { "type": "array", "items": { "oneOf": [
      { "type": "number" }, { "$ref": "#/$defs/Complex" }, { "type": "boolean" }, { "$ref": "#/$defs/NonFinite" } ] } },
    "structure": { "$ref": "#/$defs/Structure" }
  }
},
"DenseMatrixB64": { "required": ["dtype", "shape", "order", "byte_order", "data_b64", "sha256"], "…": "…" },
"MatrixRef":      { "required": ["dtype", "shape", "order", "byte_order", "encoding", "uri", "sha256", "byte_length"], "…": "…" },
"SparseMatrix":   { "required": ["format", "dtype", "shape", "indptr", "indices", "data"], "…": "…" },
"Matrix": { "oneOf": [ {"$ref": "#/$defs/DenseMatrix"}, {"$ref": "#/$defs/DenseMatrixB64"}, {"$ref": "#/$defs/MatrixRef"}, {"$ref": "#/$defs/SparseMatrix"} ] }
```

**Reference syntax (normative)**

- J-1 Schema `$ref` values MUST be standard JSON Schema 2020-12 references resolvable using only `$id` and JSON Pointer, with no AEOI-specific rules. Within one file use `#/$defs/<Name>`. For definitions in core schemas (`schemas/*.schema.json`) use `<$id>#/$defs/<Name>`, for example `{"$ref": "aeoi://schemas/common/0.4#/$defs/Matrix"}`. The shorthand `aeoi://schemas/common/0.4/Matrix` used through v0.4 treats the definition name as a path under `$id` and is invalid. Implementations MUST NOT use it in published schemas. Consumers and the conformance suite treat it as unresolvable (9.4).
- J-2 In a core schema reference, the version in `$id` MUST match the manifest's `spec` (`aeoi/0.4` corresponds to `aeoi://schemas/<name>/0.4`).
- J-3 J-1 governs independently published schema files such as `examples/<id>/input.schema.json`. M-1 requires inlined manifests for MCP resources. MCP tool `inputSchema` and `outputSchema` SHOULD likewise be inlined with no `$ref` to other documents, since most MCP clients do not fetch external schemas.

<a id="sec-3-10"></a>

### 3.10 Multiple outputs, system outputs and discrete-time conventions

Implementing the second batch of operators revealed gaps in v0.2. Operator-specific conventions would prevent agents from generalizing across calls. The following clauses are normative.

**Multiple outputs**
- R-1 The result is an object with one named field per output (e.g. `poles`, `zeros`, `dcgain` or `gain_margin`, `phase_margin`, `crossings`). Implementations MUST NOT represent multiple outputs as a positional array. Use `{unit, value}` for scalars and arrays with units, `Matrix` directly for dimensionless matrices and `c128` vectors for collections of complex numbers.

Results extended under U-6 and U-7 retain existing numeric fields and specify their scales in `result.units`. When output channels use different units, use `channel_units` as specified by the contract to avoid assigning one unit to all channels.

- R-2 The order of complex collections (poles, zeros, closed-loop poles) has no normative meaning. The reference implementation sorts by ascending real part and descending imaginary part, but consumers and parity tests MUST compare by set matching (V-5).
- R-3 For nonexistent scalar values, use the JSON strings `"Inf"`/`"NaN"` and allow them in the schema (e.g. `gain_margin = "Inf"` with corresponding frequency `"NaN"` when there is no phase crossover). Implementations MUST NOT use `null` for infinity. Reserve `null` for uncomputed or inapplicable values (e.g. a Gramian for an unstable system, with `W.DOMAIN.GRAMIAN_UNDEFINED`).
- R-4 Outputs selecting a representative value (e.g. GM/PM among multiple crossovers) MUST also return every candidate (`crossings.phase[]`, `crossings.gain[]`, `crossings.stability[]`) and document the selection rule in 10.x.

**Operators that return systems**
- R-5 Operators returning LTI systems (`convert`, `c2d`) MUST return a complete `LtiSystem` (including `ts` and `time_unit`) in `result.system`, ready for direct input to the next operator. MIMO tf uses nested arrays `num[i][j]` and `den[i][j]` (`[ny][nu]`).
- R-6 State-space realizations are nonunique. Operators returning ss MUST identify the realization in the `realization` enum. Values include `identity`, `controllable_canonical` (SciPy `tf2ss` convention, first row of A = −a₁…−aₙ and B = e₁. For zpk→ss, expand the product to tf first, PY-38), `block_diagonal_controllable_canonical` (per MIMO tf element, blocks in row-major (i, j) order, block (i, j) occupying only column j of B and row i of C, 10.4 CV-2), `ss2tf_characteristic_polynomial`, `expanded_product`, `polynomial_roots`, `invariant_zeros_eigenvalues_markov_gain` and, from v0.3.5, `polynomial_product`, `polynomial_sum`, `polynomial_feedback`, `series_block`, `parallel_block`, `feedback_block`, `pid_closed_form` and `pade_coefficients`. v0.3 does not compute minimal realizations (minreal). MIMO conversions yielding nonminimal realizations MUST issue `W.DOMAIN.NONMINIMAL_REALIZATION`. This includes both MIMO tf→ss and MIMO ss→tf with a shared denominator (10.4 CV-3).
- R-7 The ss→tf convention follows SciPy `ss2tf`. Compute den = det(sI − A) by expanding the eigenvalue product, and numᵢⱼ = det(sI − A + bⱼcᵢ) + (dᵢⱼ − 1)·den. All elements share one denominator. Set the leading numerator coefficient exactly to dᵢⱼ before stripping leading zeros. With `normalize = true` (default), the denominator is monic.
- R-8 In v0.3, zpk represents SISO only. MIMO → zpk MUST return `E.DOMAIN.MIMO_NOT_SUPPORTED` (remediation suggests `to: "tf"` or per-channel calls). For ss→zpk, compute gain k = C·A^{r−1}·B with r = #poles − #zeros, using the zero count from the R-9 reduction without testing Markov parameters for zero or using polynomials. For r = 0, k = D. This clarification in v0.4.21 (PY-41) replaces “first nonzero Markov parameter”, which required an unspecified floating-point threshold.
- R-9 Zeros are invariant zeros (finite s where the Rosenbrock system matrix loses rank). If the system matrix lacks full normal rank (e.g. an identically zero transfer function), zeros are undefined. Operators returning zero sets (`poles_zeros`) MUST return `E.DOMAIN.DEGENERATE_SYSTEM` and MUST NOT return the empty set to imply there are no zeros. `convert` returns a representation, so it expresses SISO G ≡ 0 as zpk with k = 0 (10.4 CV-5, PY-42). The normal-rank test specified in v0.4.21 evaluates the singular values of G(s_k) = C(s_kI − A)⁻¹B + D at s_k = (1 + ‖A‖_F)·(0.6180339887 + 1.2360679775·k·j), k = 1, 2. Classify as rank deficient only if σ_min ≤ 1e-11·(‖D‖_F + ‖C‖_F·‖(s_kI − A)⁻¹B‖_F) at both points. To compute zeros, apply a rank-revealing reduction to (A, B, C, D) and its dual once each (Emami-Naeini – Van Dooren, rank tolerance 10·(n + max(m, p))·u·‖[A B; C D]‖_F) to obtain square invertible D_r. The zeros are eig(A_r − B_r·D_r⁻¹·C_r). Return `DEGENERATE_SYSTEM` also if the reduction fails to produce square invertible D_r.

**Discrete time**
- D-1 `ts > 0` denotes a discrete-time system. Frequencies use rad/s throughout. The valid discrete-time band is [0, π/ts].
- D-2 Evaluate DC gain at s = 0 for continuous time and z = 1 for discrete time. An uncanceled pole yields `±Inf` + `W.DOMAIN.INFINITE_DC_GAIN`. A 0/0 yields `NaN` + `W.DOMAIN.UNDEFINED_DC_GAIN` (encode nonfinite values as strings per §3.3 R-2, `control.lti.dcgain`, 10.55). Stability requires Re λ < 0 in continuous time and |λ| < 1 in discrete time. For negative unity feedback, closed-loop stability (`closed_loop_stable` in `margin`, `loopsens` and `nyquist`, v0.4.36) also uses a boundary band. Roots within distance ≤ 1e-8 of the imaginary axis or unit circle (10.54 NQ-2) count as unstable in all three operators (NQ-7, X-4c).
- D-3 Discrete impulse response scaling MUST be explicit. Use `discrete_scaling = "unit_area"` (default, u₀ = 1/ts as in python-control, approximating the continuous impulse response) or `"unit_pulse"` (u₀ = 1, Kronecker δ).
- D-4 The continuous impulse response is y(t) = C·e^{At}·B. Since D·δ(t) cannot be sampled, implementations MUST omit that term, return D in `result.direct_feedthrough` and issue `W.DOMAIN.DIRECT_FEEDTHROUGH_IGNORED`.
- D-5 Discretization follows SciPy `cont2discrete` with the same state coordinates. zoh uses an augmented matrix exponential. foh combines blocks of expm([[A·T, B·T, 0], [0, 0, I], [0, 0, 0]]) (Ad = Φ, Bd = Γ₁ − Γ₂ + Φ·Γ₂, Cd = C, Dd = D + C·Γ₂). For tustin with α = T_w/2, Ad = (I−αA)⁻¹(I+αA), Bd = (I−αA)⁻¹B·T_w, Cd = C(I−αA)⁻¹, Dd = D + ½·C·Bd. With prewarping, T_w = 2·tan(ω_p·T/2)/ω_p, otherwise T_w = T.
- D-6 Discrete `margin` uses the bilinear map z = (1+w)/(1−w) (ν = tan(ω·ts/2)) to reduce unit-circle crossover detection to finding roots of real polynomials. Search for phase crossovers only at θ = ω·ts ∈ [0, π), excluding crossovers exactly at Nyquist as in python-control 0.10.2 (see 11.4). The stability margin is the minimum of |1 + G(e^{jθ})| over [0, π]. Include endpoints θ = 0, π (always stationary for real-coefficient systems) as candidates when they are local minima.

**Enumerated options**
- O-1 Options changing the mathematical definition MUST be enums with defaults in the input schema and echoed in the result (e.g. `c2d.method ∈ {zoh, foh, tustin}`, `lyap.type ∈ {continuous, discrete}`, `convert.to ∈ {tf, ss, zpk}`, `impulse.discrete_scaling ∈ {unit_area, unit_pulse}`, `c2d.output_kind ∈ {same, tf, ss, zpk}`).
- O-2 Incompatible option combinations MUST return `E.VALIDATION.OPTION_CONFLICT` with a remediation patch removing the conflicting item (e.g. `prewarp_frequency` applies only to `tustin`). Implementations MUST NOT silently ignore options.
- O-3 Equations MUST specify sign conventions. For `lyap`, continuous time uses A X + X Aᵀ + Q = 0 and discrete time uses A X Aᵀ − X + Q = 0 (python-control `lyap(A, Q)` / `dlyap(A, Q)`, SciPy `solve_continuous_lyapunov(A, −Q)` / `solve_discrete_lyapunov(A, Q)`). For `dlqr`, u = −Kx and the cost is Σ xᵀQx + uᵀRu + 2xᵀNu.

<a id="sec-3-11"></a>

### 3.11 Usability for LLM function calling

End-to-end tests of 12 operators via a cloud LLM (Gemini function calling) showed that information available to humans and programs can be invisible to the model. Function-calling interfaces accept only a JSON Schema subset and discard unknown keywords. For `oneOf` failures, jsonschema merely reports that no branch matches, giving the model no way to recover. The following requirements are normative. F stands for function calling. Early v0.3.1-draft text used M-1 – M-6, later renamed to avoid a collision with manifest rules M-1 – M-6 in Chapter 2.

- F-1 Every top-level input schema property MUST have a `description` specifying physical meaning, dimensions (e.g. `[n,m]`), units and defaults. Enums SHOULD explain each value (e.g. give equations for `c2d.method` and `lyap.type`). The reference implementation supplies these centrally in `scripts/write_manifests.py`.
- F-2 Constraints expressed solely in extension keywords (e.g. `x-aeoi-shape-constraints`) MUST also appear in the description because function-calling subsets discard unknown keywords.
- F-3 For `E.VALIDATION.SCHEMA`, `details.violations` MUST identify leaf-level violations. On `oneOf` failure, implementations MUST first identify the intended branch by its unique required fields (`data` / `data_b64` / `uri` / `format` for Matrix), then by string-constant discriminators present in every branch (`kind`, `mode`, etc.). For missing or invalid discriminators, report the field and available choices directly. If still ambiguous, recursively diagnose the branch with the fewest violations. Implementations MUST NOT use constants present in only some branches (e.g. `order` for binary/reference Matrix encodings) as discriminators. A oneOf failure for `{dtype, shape, data}` MUST NOT be reported as missing `order`. A frequency grid violation (`mode` = `explicit` / `logspace`) MUST include a valid, copyable example in `message` (reference implementation: `{"mode":"explicit","values":[0.1,1,10],"unit":"rad/s"}` or `{"mode":"logspace","min":0.1,"max":100,"n":50,"unit":"Hz"}`). Implementations MUST NOT return only “is not valid under any of the schemas listed in the 'oneOf' keyword”. `message` SHOULD include the first violation verbatim.
- F-4 Lossless representation fixes SHOULD be offered as `modify_input` remediation with `confidence: "high"` and `requires_user_confirmation: false`. The reference implementation converts rectangular nested arrays `[[…],[…]]` to row-major `DenseMatrix` without changing values (patch ID `nested_array_to_dense`), flattens nested rows in the `data` field of `{dtype, shape, data}` matrices to a one-dimensional row-major array, including matrices inside nested objects (`flatten_matrix_data`), and lifts `explicit`/`logspace` frequency-grid wrappers into a flat object with top-level `mode` (`flatten_frequency_grid`). Use `lossless_schema_fix` for multiple kinds of fixes together. Ambiguous fixes (e.g. deciding whether a one-dimensional array is a row or column vector) MUST NOT receive automatic patches.
- F-5 **Never invent physically meaningful inputs.** Physical inputs with no safe default (sampling period `ts`, frequency units `rad/s`/`Hz`, etc.) MUST be required fields. Offer only `ask_user` when missing. The following rules apply.
  - (a) Operators MUST NOT set defaults for these inputs. The input schema MUST mark them with `"x-aeoi-provenance": "user"` (v0.3.1 example: `ts` in `control.lti.c2d`). Their description MUST state “The user must supply this value. If missing, ask first. Never assume a value.”
  - (b) Bindings and system prompts MUST NOT fill in values or insert common choices (e.g. 0.1 s). Model-facing tool descriptions MUST list these parameters and say “If the user has not supplied them, ask first and do not call the tool.” The system prompt MUST include the same rule.
  - (c) Bindings SHOULD require the model to quote a source for each `x-aeoi-provenance: "user"` parameter (the reference implementation adds a required `_user_quote` object keyed by parameter name). Check that the quote occurs verbatim in the user's own messages, excluding binding-injected prompts (substring match after removing whitespace and LaTeX symbols such as `$` and `{}`), and that it contains the same numerical value. Numeric matching MUST support at least the SI prefixes k/M/m/µ (also kilo/mega/milli/micro, K, u/μ, G, n) followed by recognized units (Hz, s, rad/s, etc.). Thus `3.5kHz` matches 3500. Do not convert a prefix without a unit, e.g. `3.5k` alone. If and only if the quote includes an explicit unit and the schema declares a unit for the parameter (`x-aeoi-unit` or inferred from a `_hz` / `_rad_s` suffix), the binding MUST also convert between angular and cyclic frequencies (Hz ↔ rad/s) using 2π. Thus `85 Hz` matches `wc_rad_s = 534.07` and `3.5kHz` matches `21991` rad/s. Unitless quotes MUST NOT undergo Hz↔rad/s conversion (`85` alone does not match 534.07). After conversion to parameter units yields y, parameter x matches y if and only if `|x − y| ≤ 10^{-6}·max(|x|, |y|, 10^{-12})` or all of the following hold for some integer d ∈ {0,…,8}: x equals y rounded to d decimal places, `|x − y| ≤ ½·10^{-d}` and `|x − y| ≤ 10^{-4}·max(|x|, |y|, 10^{-12})`. This covers decimal rounding such as 534.07 ≈ 85·2π and 21991 ≈ 3500·2π. The relative 10^{-4} cap prevents matching an unrelated magnitude, e.g. using `0` in “between 0 and 3.5kHz” as the source for 0.1458. Array parameters (e.g. bandpass `cutoff_hz`) MAY quote each element separately in a string separated by commas, semicolons, enumeration commas or similar delimiters, or in an array of strings. Each segment MUST occur in the user's text and every array value MUST appear across the combined quotes. If grounding fails, the binding MUST refrain from calling the operator and return `E.VALIDATION.UNGROUNDED_INPUT`. When a unique source span (including units if present) matches the parameter after conversion, remediation MUST provide a `modify_input` patch to set that field in `_user_quote` to the original span (patch ID `replace_quote_with_source_span`, `confidence: "high"`, `requires_user_confirmation: false`, e.g. replace `"3500"` with `"3.5kHz"` or `"534.07"` with `"85 Hz"`). Otherwise it MUST list unit-bearing spans from the user's text compatible with the parameter unit in `details.candidate_spans` and include `ask_user`. Remove `_user_quote` before calling the operator. The operator schema remains unchanged.
  - (d) This check blocks unsourced numbers. It cannot detect a model selecting the wrong number from the user's text. The evaluation (8.4) includes dedicated trap questions for that case.
- F-6 When exposing operators to an LLM, bindings MAY narrow the input surface (retain only `DenseMatrix` encoding and hide host-owned or optional fields such as `exec`, `time_unit` and `*_names`). They MUST publish a list of lossy mappings (8.4). Operators MUST still validate against the full input schema. Results sent to the model MAY sample long arrays, marking the original shape and retained indices with `_downsampled`. The envelope shown to the user MUST remain intact (B-1).
- F-7 **Three sources of inputs have different quotation requirements.** `x-aeoi-provenance` takes one of the following values. Absence of this keyword indicates an ordinary required or optional field. The binding adds no `_user_quote` for it.
  - `"user"` indicates measurements with no safe default. F-5 applies (check quotes and offer only `ask_user` if missing). Current `user` fields include `ts` in `c2d`, `sample_rate_hz` in `fft` and `butter`, cutoff frequencies in `butter`, `wc_rad_s` in `pidtune` and `dx` in `trapz`. Nonmeasurement values specified in the problem (integration bounds, root brackets, initial values, parameters, optimization constraints and orders) are `supplied`. Fields with defaults MUST NOT be `user` (F-5(a)). Items such as integration variable names are `convention`.
  - `"convention"` indicates **defining parameters** of a metric or interconnection. Their specified defaults form part of operator semantics. Use defaults when omitted. Results MUST echo the actual values used, including overrides. Bindings MUST NOT require `_user_quote`. System prompts MUST NOT describe using a default as assuming a physical quantity missing from the user's input. In v0.3.5, `feedback.sign` defaults to −1, `stepinfo.rise_time_limits` to `[0.1, 0.9]`, `stepinfo.settling_threshold` to `0.02`, PID `form` to `parallel` and `Ki`/`Kd`/`Td`/`Tf` to 0 (term absent).
  - `"supplied"` indicates numbers with no safe default that **need no verbatim quote** from the user. The caller must supply them. Omission is a schema error with only `ask_user` remediation. The binding MUST NOT add `_user_quote`. Values may be design choices (PID `Kp`, Padé `order`) or derived from other values in the problem (Padé `delay`, e.g. t2−τ, absent from the text). The system prompt MUST forbid filling in common choices and require asking first if neither the user nor the problem supplies the value and it cannot be derived. In design evaluations with no user to ask, the evaluation prompt MAY specify a fallback (e.g. “Use 10 if order is missing and disclose it in the explanation”). Such a fallback belongs in the prompt and MUST NOT become an operator default.

- F-8 **Operators report conflicts between mutually exclusive options.** In EngDesign XG_12, the model included `Ki`/`Kd` with `form=standard`, then switched to parallel and supplied `Ti: 0`. The raw schema message “0 is less than or equal to the minimum of 0” left the model needing 4 steps to obtain a controller. XG_02 also wasted a turn on an extraneous `Ti=0`. The following rules apply.
  - (a) The operator's validate routine MUST check mode-specific field groups (PID parallel vs. standard, or named roles vs. positional arguments for `series`/`feedback`). It MUST NOT rely solely on schema keywords such as `oneOf`/`not`. Function-calling subsets may discard them (8.4 table) and validation failures do not identify the conflicting pair to the model. Conflicts MUST return `E.VALIDATION.OPTION_CONFLICT` with `conflicting_fields`, the effective mode (e.g. `form`) and whether the caller explicitly supplied it (`form_given`) in `details`.
  - (b) Remediation MUST provide directly applicable JSON Patch operations. Use `remove` only for fields **actually present** in the request, because removing a nonexistent path fails. Change the mode field using `add`/`replace`. Offer a mode change only if every field is valid in the other mode (e.g. never suggest standard for `Ti ≤ 0`). If both approaches require guessing caller intent, set `confidence` to `medium` and the operator MUST also provide `ask_user`.
  - (c) For prohibited values with physical meaning, errors MUST explain the reason in a sentence instead of quoting the schema comparison. `Ti = 0` means no integral term. The reference implementation reports `OPTION_CONFLICT` with “Omit Ti for no integral term. Do not write 0.” The `omit_integral` patch removes `Ti`. Negative `Ti`/`Td`/`Tf` values yield `E.VALIDATION.RANGE`. The `pid` 0.4.0 input schema therefore dropped `exclusiveMinimum` for `Ti` in favor of operator validation (G-2 MINOR, unchanged set of accepted inputs with more specific errors).
  - (d) Tool descriptions (F-1) MUST label each mode-specific field “Only for form = …” and state “Omit unneeded terms. Do not use 0 as a placeholder.”

<a id="sec-3-12"></a>

### 3.12 System composition, cross-call use and approximation

The second batch of operators could analyze an existing LTI system but could not connect it to another one, forcing manual polynomial multiplication in design tasks. Implementing interconnections exposed five specification gaps in v0.3.4. The following requirements are normative (I = interconnection).

**Returned systems serve as inputs to subsequent calls**
- I-1 Operators returning LTI systems MUST place a complete `LtiSystem` in `result.system` (§3.10 R-5). It MUST be usable unchanged as input to any operator accepting `LtiSystem`, including another composition operator. Operators MUST NOT return a handle or object ID in its place.
- I-2 `result.composition` MUST include `operation` and a `sha256` for each operand (JCS-SHA-256 over **the operand's JSON value as supplied in this request**, with the same normalization as input_hash). Constructors without system operands (`pid`, `pade`) use `parameters_sha256` over the echoed parameters object with the same hashing procedure. `minimal` is null because v0.3.5 performs no common-factor cancellation, as with `convert`. Omitting an entire PID term for zero gain follows the definition and requires no minreal operation.
- I-3 **Receipts do not nest.** The downstream `fingerprint.request` already binds all operand coefficients, giving machine-verifiable provenance for the composition. The optional `lineage` input (an array of upstream `receipt.fingerprint.request` strings) MUST be echoed unchanged in `composition.lineage`, and `lineage_checked` MUST be false. Operators MUST NOT verify lineage and MUST NOT report its absence as an error. Receipt `assumptions` remain the static manifest list, checked entry by entry. Do not insert lineage into assumptions at runtime.
- I-4 The two `ts` values MUST match exactly (equal parsed f64 values with no tolerance). Mixing continuous and discrete time or two different sampling periods yields `E.DOMAIN.SAMPLE_TIME_MISMATCH` with only `ask_user` remediation. Sampling period remains an F-5 `user` field. Composition operators cannot choose one.
- I-5 The feedback equations are normative and independent of proprietary documentation. `sign` ∈ {+1, −1}, default −1.
  - u₁ = u + sign·y₂, y₁ = sys1(u₁), u₂ = y₁, y₂ = sys2(u₂), y = y₁.
  - SISO rational form uses num = conv(num₁, den₂), den = conv(den₁, den₂) − sign·conv(num₁, num₂).
  - Omitting sys2 implies unit gain matching the output dimension of sys1. A nonsquare sys1 yields `E.VALIDATION.SHAPE`.
  - Series means sys2·sys1 (sys1 feeds sys2). Parallel means sys1+sys2.
- I-6 For SISO with both operands tf or zpk, use polynomials (expand zpk first) with `realization` set to `polynomial_product` / `polynomial_sum` / `polynomial_feedback`. If either operand is ss, the system is MIMO or `output_kind` is `ss`, use block formulas with `realization` set to `series_block` / `parallel_block` / `feedback_block` (sys1 states first). If `output_kind = tf` uses block formulas, then convert ss→tf under R-7, set `realization` to `ss2tf_characteristic_polynomial` and issue `W.DOMAIN.NONMINIMAL_REALIZATION` for MIMO.
- I-7 **Improper operands.** Composition operators and `pid` MAY accept tf/zpk with relative degree 1…`limits.max_relative_degree` (8 in the reference implementation) because ideal differentiation is a valid controller term. Analysis operators (step, bode, margin, c2d, stepinfo) still reject improper systems. For an improper result, implementations MUST set `proper: false` and issue `W.DOMAIN.IMPROPER_RESULT`. Requesting an ss realization of an improper system yields `E.DOMAIN.IMPROPER_SYSTEM`. Remediation includes at least “switch to tf” (lossless if a polynomial path exists) and `ask_user` (the caller supplies the filter time constant, never fill it in automatically).
- I-8 For the algebraic loop E = I − sign·D₂·D₁, rcond(E) ≤ n·u·10⁴ (u is unit roundoff) or a denominator polynomial reducing to 0 yields `E.DOMAIN.ALGEBRAIC_LOOP`. For 1e-8 > rcond > this threshold, return the result with `W.NUMERICAL.ILL_CONDITIONED`. The criterion is invariant under scaling E.
- I-9 Successful results MUST include a postcondition checking interconnection identities at several test points away from poles (series G = G₂G₁, parallel G = G₁+G₂, feedback (I − sign·G₁G₂)G = G₁). Record the relative residual in `trust.residual`. A residual above 1e-5 makes this check false and the receipt claim `unverified` (E-11).

**Step metrics have their own tolerances**
- I-10 `control.lti.stepinfo` samples exactly as `control.lti.step` does (exact ZOH recurrence for continuous systems, with tolerance class T2 describing that trajectory). Rise, settling and peak times are **grid coordinates**. For threshold crossings, take the first sample satisfying sgn·(y − threshold·y∞) ≥ 0. Settling time is the grid point following the last |y/y∞ − 1| ≥ threshold. Do not interpolate. The difference from the continuous crossing time is ≤ dt. Implementations MUST record it in `error_estimate.time_quantization_s` and MUST NOT include it in T2 rtol. Parity compares identical grids and thresholds and requires equality of time values under this definition (the reference implementation allows absolute 1e-8 for rounding, excluding a one-step discrepancy).
- I-11 Thresholds are F-7 `convention` values and MUST be echoed in `result.definition`. Use DC gain for the steady-state value, independent of the final sample. Overshoot and undershoot are percentages.
- I-12 For systems lacking asymptotic stability (any continuous pole with Re λ ≥ 0 or discrete pole with |λ| ≥ 1), set fields depending on y∞ (rise, settling, overshoot, undershoot, steady state) to null. Report `peak` / `peak_time` over the window with `window_limited = true` and `W.DOMAIN.UNSTABLE_SYSTEM`. For an asymptotically stable system that fails to remain in the settling band by t_final, set `settling_time` to null and issue `W.DOMAIN.NOT_SETTLED`. An insufficient window establishes only that settling was unobserved, so `"Inf"` would be unjustified. For DC gain equal to 0, set rise, settling and overshoot to null with `W.DOMAIN.ZERO_DC_GAIN`. If DC gain is infinite and the remaining poles stable enough for the algorithm to return infinity (same test as step), `steady_state` is `"Inf"`. Integrator poles on the imaginary axis fall under the first rule of I-12. Steady state is null and peak is window-based.

**Approximation and rounding**
- A-1 When a result approximates a named mathematical object beyond mere f64 rounding, the operator MUST include in `result.approximation` the `target`, `method`, matched Taylor order, next-order coefficient, a computed `certificate` specifying its grid and a `bound`. Without a rigorous upper bound proved in this specification, `bound` MUST be null with `bound_kind` set to `none`. Implementations MUST NOT put approximation error in the field describing coefficient accuracy.
- A-2 The receipt's `exactness.bound` copies only the rounding bound for the coefficients or trajectory. When `trust.approximation` exists, receipt `evidence.approximation` MUST copy it. Operators without approximation MUST NOT include this field, preserving previously published receipt bytes. `evidence.approximation` is optional in the envelope schema.
- A-3 `control.lti.pade` computes the [N/N] Padé approximant of e^{−θs}. Its coefficient recurrence is equivalent to Algorithm 11.3.1 in Golub & Van Loan, *Matrix Computations*, 3rd edition, normalized by the leading denominator coefficient at each step to prevent unnormalized products from losing f64 precision at N ≳ 10. Both `delay` and `order` are F-7 `supplied` fields without defaults. Tolerance class T1 covers only coefficients. The certificate gives the maximum of |e^{−jωθ} − R(jω)| over 32 imaginary-axis points, ω_k = θ⁻¹·10^{−2+4k/31}, k = 0…31.

**Requirements for introducing a tuning operator**
- A-4 v0.3.5 omitted `pidtune`. A tuning operator requires advance specification of the plant class (e.g. an already reduced first-order plus dead-time model), the metric minimized or satisfied, solution uniqueness and failure codes. Without all four, the algorithm is merely an implementation default and cannot serve as an operator. In v0.4.6, `control.design.pidtune` meets all four requirements under 10.16 PT-1 – PT-6.

<a id="sec-3-13"></a>

### 3.13 Loop roles, single-call analysis and handles

In a live EngDesign model run (`reports/design-live.md`, 7 tasks), the model used correct operators but obtained incorrect systems. In XG_13, `feedback(sys1 = plant, sys2 = controller)` put the controller in the feedback path, yielding G/(1+CG), then the model cascaded an extra 1/s after closing the loop. In Ziheng_03, it sent closed-loop T to `margin` as open-loop L and incorrectly expanded (0.5s+1)(s+1)(2s+1) mentally. In XG_11 it assembled progressively higher-order denominators by hand and lost the plant's 169. In XG_02, the target bandwidth was about 85 Hz, but with no way to read the bandwidth for plant×controller, it submitted a gain yielding a bandwidth of 0. The tools worked correctly, but the interface made these mistakes easy. The following requirements are normative (K = loop).

- K-1 **Named roles.** Composition operators MUST accept named roles. `series(controller, plant)` gives L₀ = plant·controller. `feedback(plant, controller, sensor)` gives T = G·C/(1 + H·G·C), with `controller` always in the forward path and `sensor` in the feedback path. Omitting `controller` implies unit gain (`composition.controller_implicit = true`). Omitting `sensor` implies unity feedback as for omitted sys2 in I-5. Positional `sys1`/`sys2` remain available with unchanged I-5 semantics for compatibility. **Mixing both forms in one request MUST yield `E.VALIDATION.OPTION_CONFLICT`** (F-8), with two remediation patches keeping only named roles or only positional arguments. Roles specify SISO/MIMO direction without changing the mathematics. `feedback(plant=G, controller=C, sensor=H)` and `feedback(sys1=series(C,G), sys2=H)` are bitwise identical.
- K-2 **Fixed topology.** Single-loop negative feedback follows r → e = r − H·y → C → G → y. Positive feedback still uses `sign = +1`. Named calls MUST write this topology as text in `composition.topology` for models and readers to verify.
- K-3 **Label open and closed loops.** Named calls MUST include `composition.loop_role`, with `open_loop` for `series` and `closed_loop` for `feedback`. Positional calls omit this key to preserve v0.3.5 bytes. Tool descriptions (F-1) MUST identify which result is L and which is T and state “`margin` accepts only L. Use T for `stepinfo`/`step`.”
- K-4 **Single-call loop analysis with `control.analysis.loopsens`.** Inputs are `plant` (required), `controller` and `sensor` (optional as in K-1), optional `time` (when supplied, compute step metrics for T), `rise_time_limits`, `settling_threshold` and `bandwidth_drop_db` (F-7 `convention`, default −3). Outputs include `open_loop` = H·G·C, `closed_loop` = T, `sensitivity` = 1/(1+L), closed-loop poles and `closed_loop_stable`, `margins` for L and `step_metrics`. Results MUST match the primitive chain (K-1 `series`/`feedback` → `margin(L)` → `stepinfo(T)`). The reference implementation directly invokes these operators (DynOperator). Golden data uses python-control `series`/`feedback`/`stability_margins`/`bandwidth`/`step_info` (`scripts/golden/gen_golden_loopsens.py`, 12 cases). On a suboperator error, set that field to null, issue `W.DOMAIN.ANALYSIS_SKIPPED` with the suboperator error code in `details.code` and return the remaining fields normally. Forward suboperator warnings unchanged except for a path prefix (e.g. `/margins/…`). Only SISO is supported. Sampling periods follow I-4.
- K-5 **Frequency field units.** Returned frequency field names MUST carry unit suffixes and provide both units. Use `gain_crossover_rad_s` / `gain_crossover_hz` for the open-loop crossover (|L(jω)| = 1) and `bandwidth_rad_s` / `bandwidth_hz` for closed-loop T bandwidth. `_hz` MUST equal `_rad_s / 2π` exactly. The bandwidth definition MUST be echoed in `bandwidth_definition` as `{drop_db, reference: "dc_gain", of: "closed_loop", method}`. Take the first frequency at which |T(jω)| < |T(0)|·10^{drop_db/20}. For continuous systems, find roots using the even-polynomial formulation of |T(jω)|² in ω² and refine by bisection. For discrete systems, locate the first crossing on a grid in (0, π/ts) and bisect. Unstable or improper T, DC gain of 0 or infinite DC gain yields null with `W.DOMAIN.ANALYSIS_SKIPPED`. Stable T that never drops below threshold over the entire frequency range (e.g. biproper with high-frequency gain at or above threshold) yields `"Inf"`, consistent with python-control `bandwidth`. Compute bandwidth for the closed loop around plant·controller, including the controller.
- K-6 **Pass systems unchanged.** The returned `result.system` (and `open_loop` / `closed_loop` / `sensitivity`) itself serves as the I-1 handle. Bindings MUST NOT sample, truncate or rewrite any `LtiSystem` sent back to a model (F-6 `_downsampled` applies only to time/frequency arrays). System prompts and tool descriptions MUST state “Pass the system JSON returned by the previous tool unchanged as the next tool's argument. Do not retype or simplify coefficients.” Every `LtiSystem` parameter in an `input` description MUST carry this instruction. Models SHOULD use `series` to multiply factors supplied in the problem instead of expanding them manually.

<a id="sec-3-14"></a>

### 3.14 Method registration and selection

Through v0.3.6, each operator version had one method. The manifest fixed `receipt.method_id` and the receipt echoed it in `method.id`. Changing implementations or algorithms required a new operator version. Users could not require an audited library. In v0.4 an operator can register multiple methods and a request can select among them.

**Operator IDs identify computations. Method IDs identify how to perform them.** For example, `control.math.lyap` is an operator ID (M-2), while a method ID (4.3 R-1) might be `aeoi:lqr:sign-function+kform-newton-kleinman-dot2`. Each algorithm for an operator can have its own exactness class, error bounds and assumptions. The following clauses are normative. The reference implementation supports resolution, receipts, replay and host policy merging (`aeoi-core::method`, `aeoi-bridge`), though each operator still registers only one method.

**Registration**
- MS-1 The manifest's `receipt` (4.3 R-1) describes the `default` method. Its `method_id` is the default method ID. Register other methods for this operator in the optional `receipt.alternatives[]`. Each entry has the same structure as `receipt` (`method_id`, `assumptions`, `exactness`, `postconditions`, and optional `coverage` and `guards`), plus required `backend` (the M-6 object) and `algorithm` (the M-5 sentence), and optional `determinism` and `tolerance_class` (inherited from the operator by default). The allowed set is `{receipt.method_id} ∪ {alternatives[].method_id}`. An operator without `alternatives` has one method. Existing v0.3 manifests need no changes.
- MS-2 Method ID namespaces. Reference method IDs begin with `aeoi:` (as in `aeoi:lqr:…`). Other implementations MUST use their own prefix in the form `<implementation>:<short operator name>:<algorithm>` and MUST NOT use `aeoi:`. Method IDs MUST be unique within an operator. The manifest schema restricts `method_id` to `^[a-z0-9_.:+-]+$`.
- MS-3 **Each method independently satisfies all operator requirements.** Each registered method MUST pass the operator's parity tests independently (7.1, 9.4). Assess `trust.accuracy_grade`, `reproducibility.determinism`, `tolerance_class` and credentials (§7.4 V-7) for the **method actually used**. Do not register untested methods. The receipt's exactness class, error bounds and assumptions MUST match the registration of the selected method.
- MS-4 Versioning (9.2). Adding a method falls under G-2 (MINOR). Changing `default` changes `output_hash` for default requests and MUST be treated as a change of default that affects results under G-1. Removing a method also falls under G-1 because existing requests may name it in `require`.

**Selection**
- MS-5 Requests can supply an optional `method_policy` object in `exec` (a new property of `ExecOptions`).
  - `require` is an array of method IDs. This **hard constraint** limits selection to the listed methods.
  - `constraints` imposes **hard constraints** through two keys. `min_exactness` sets a lower bound on the exactness class (`exact` > `correctly_rounded` > `approximate`). The selected method MUST meet or exceed it. `backend_library_in` lists libraries. The selected method's `backend.library` MUST appear in this array, allowing a caller to require a particular audited library.

  v0.4 omits soft preferences, including the proposed `prefer`. Each policy item is a hard constraint. Compliance is binary, so the receipt need not report a degree of satisfaction. Preferences can be added if needed (12.1, item 16).

  `method_policy` belongs in `exec` because it selects the procedure for a fixed computation. Under P-2 it is excluded from `input_hash`, leaving `fingerprint.request` unchanged. The same problem has the same request fingerprint under any policy, while the answer (`fingerprint.result`) can vary by method. This preserves the distinction in 4.3 R-3.
- MS-6 Resolution. The candidate set is the intersection of the allowed methods, `require` (if supplied) and the methods satisfying `constraints`.
  - An empty set MUST produce `E.VALIDATION.METHOD_UNAVAILABLE` (5.1). Include the reasons in `details` (unregistered IDs in `require`, unmet constraints), along with the currently allowed methods and their declarations. Offer `modify_input` (an RFC 6902 patch removing or relaxing `method_policy`, with `requires_user_confirmation: true` because the policy may be deliberate, X-6) and `ask_user` as remediation. The implementation MUST NOT silently fall back to a method that violates a hard constraint.
  - For a nonempty set, use `default` if it is a candidate. If `default` is absent, select the first candidate in manifest order (`receipt` followed by `alternatives[]` in order). Selection is deterministic and depends only on the manifest and policy.
- MS-7 Receipts. When the request includes `exec.method_policy`, the receipt in a success envelope MUST include `method_selection` in the form `{ "policy": <echoed policy>, "used": "<method ID>" }`. Without `method_policy`, the receipt is byte-for-byte identical to v0.3 (as in E-12 and A-2, optional fields appear only where applicable). `method.id` always identifies the method used and `method.routine` comes from its `backend.routine`.
- MS-8 Implementations unfamiliar with `method_policy`. Since `ExecOptions` is closed (3.3 R-4), older implementations return `E.VALIDATION.SCHEMA` for this field. Implementations MUST NOT ignore `method_policy` for compatibility. Silently bypassing hard constraints is more dangerous than reporting an error.
- MS-9 Replay (4.3 R-5). If the receipt contains `method_selection`, replay MUST rerun with `exec.method_policy = {"require": [<used>]}`. The original policy may have come from a host (MS-10) whose policy is unavailable at replay time. The `used` field identifies the method that produced the result. If unavailable in the replay environment, the operator returns `E.VALIDATION.METHOD_UNAVAILABLE` and verify sets `verdict` to the new value `method_unavailable`. R-5 still governs comparisons (bitwise or within tolerance). Comparisons across different methods fall under conformance testing in 9.4.

**Who sets the policy**
- MS-10 Policies come from the host or deployment layer (user or organizational requirements such as audited libraries only) and from the model-generated request. Intersect the two policies by intersecting `require` and applying the stricter `constraints` (the higher `min_exactness` and the intersection of `backend_library_in`). Report an empty candidate set under MS-6. The request MUST NOT be able to relax the host policy. The binding merges the host policy into `exec.method_policy` before calling the operator. This changes the request, leaving the result untouched as required by B-1. The operator processes only the `exec.method_policy` it receives.
- MS-11 LLM bindings hide `exec` by default (F-6), preventing models from changing the policy. The binding still injects host policy under MS-10. The tool description SHOULD list currently allowed methods (F-1) so the model knows what is available. If a binding allows a model to propose a `method_policy`, it can only tighten the host policy.

<a id="sec-3-15"></a>

### 3.15 Expression language

Through v0.4.7, operator inputs were data such as numbers, arrays and systems. An ODE's right-hand side f(t, y) is a function. JSON can carry only data. Executing supplied code (Python or MATLAB anonymous functions) would be unsafe and difficult to reproduce across interpreters and versions. v0.4.8 introduced a small expression language for passing functions as data. The grammar and function table are fixed. Operators parse and evaluate expressions without executing supplied code. All future operators that accept user functions (nonlinear equations, optimization objectives, integrands) reuse this section. The reference implementation is in `aeoi-numeric::expr`. The golden data generator contains an independent Python implementation (`scripts/golden/gen_golden_ode.py`) written solely from this section.

- EX-1 **Grammar** (EBNF). Whitespace (space, tab, CR, LF) may appear between any two tokens.

  ```text
  expr    = sum
  sum     = product { ("+" | "-") product }          left-associative
  product = unary { ("*" | "/") unary }              left-associative
  unary   = ("+" | "-") unary | power
  power   = primary [ "^" unary ]                    right-associative: 2^3^2 = 2^(3^2) = 512, -x^2 = -(x^2), 2^-1 = 0.5
  primary = number | name | name "(" expr { "," expr } ")" | "(" expr ")"
  number  = digits [ "." { digit } ] [ exponent ] | "." digits [ exponent ]
  exponent= ("e" | "E") [ "+" | "-" ] digits
  name    = ( letter | "_" ) { letter | digit | "_" }
  ```

  Precedence increases from binary `+ -` through `* /` and unary `+ -` to `^`. Exponentiation binds more tightly than unary negation, as in mathematical notation and MATLAB. Excel evaluates `-2^2` as 4. Here `- -2^2*3` evaluates to −((−(2²))·3) = +12. Only `^` denotes exponentiation. Both `**` and MATLAB's `.^` are syntax errors. Only ASCII characters are allowed. `×`, `÷`, `·` and `²` trigger `non_ascii` with the character position.
- EX-2 **Names.** An expression can reference only variables declared by the operator (for ODEs, `t`, state names and parameter names, see 10.18 OD-1), functions in the table and the constant `pi`. Names are case-sensitive. Variable names MUST follow the `name` grammar, MUST NOT coincide with function names, `pi` or operator-reserved names (`t` for ODEs), and MUST NOT repeat within a scope. Violations produce `bad_name` or `duplicate_name`. An undeclared name produces `unknown_name`. The language has no assignments, conditionals, loops or user-defined functions. Evaluation always terminates in O(number of nodes) time.
- EX-3 **Function table.** Names are reserved. Incorrect argument counts produce `arity`.

  | Function | Arguments | Definition |
  |---|---|---|
  | `sin` `cos` `tan` `asin` `acos` `atan` `sinh` `cosh` `tanh` `exp` `log` `log10` `sqrt` `abs` | 1 | Corresponding IEEE-754 / C functions. `log` is the natural logarithm |
  | `atan2(y, x)` | 2 | y comes first (as in C, MATLAB and NumPy), range (−π, π] |
  | `hypot(x, y)` | 2 | √(x² + y²) without intermediate overflow |
  | `min(a, b)`, `max(a, b)` | 2 | NaN if either argument is NaN. C's `fmin`/`fmax` may ignore NaNs, which would silently hide NaNs in a model |
  | `sign(x)` | 1 | for x > 0 return 1, for x < 0 return −1, for x = ±0 return +0 and NaN for NaN |
  | `a ^ b` | — | IEEE `pow` with `0^0 = 1`. A negative base raised to a noninteger power yields NaN (so `(-8)^(1/3)` does not yield −2) |

  Out-of-domain expressions such as `log(-1)` and `sqrt(-1)` produce NaN or ±Inf per IEEE without a parse error. The operator decides whether this constitutes an error based on how the value is used (OD-6 for ODEs).
- EX-4 **Evaluation order.** Evaluate the syntax tree node by node in binary64 from left to right. Implementations MUST NOT reassociate (`a + b + c` means `(a + b) + c`), MUST NOT fuse operations into FMA and MUST NOT perform algebraic simplifications that change result bits. Constant subexpressions can be precomputed because the bits are identical. Convert numeric literals to binary64 by rounding to nearest. Out-of-range literals (`1e999`) trigger `not_finite`. `+ − * /` and `sqrt` are correctly rounded. Other elementary functions come from the implementation's math library, part of the platform description in 2.1. Since v0.4.9 the reference implementation has compiled pure Rust `libm` into the binary (M-7a), using the same functions on all platforms.
- EX-5 **Size limits.** Each expression allows up to 10 000 characters, 10 000 syntax tree nodes and a nesting depth of 200. Depth follows the language structure. Each level of parentheses, function argument, unary sign or exponent of `^` adds 1. A chain of `+ − * /` at the same level (e.g. `x + x + … + x`) adds no depth. Exceeding the limits produces `too_long`, `too_many_nodes` or `too_deep`, respectively. The depth limit protects recursive descent parsers against stack overflow (X-3).
- EX-6 **Errors.** All static errors use the new code `E.VALIDATION.EXPRESSION`. The `details` object contains `path` (JSON Pointer to the offending expression, e.g. `/rhs/1`), `expression` (original text), `position` (character offset starting at 0) and `kind` (one of `syntax`, `unknown_name`, `arity`, `non_ascii`, `too_long`, `too_many_nodes`, `too_deep`, `not_finite`, `bad_name`, `duplicate_name`). The last line of `message` shows the original text with a `^` marking the error. Check all expressions before evaluating any of them so an error in the third expression cannot surface midway through computation. Remediation offers `modify_input` (rewrite the expression) and `ask_user`.
- EX-7 Implementations MUST NOT use the host language's `eval` or any mechanism capable of executing code and MUST NOT accept syntax or functions beyond this section, even for convenience. Two conforming implementations assign the same semantics to the same expression. The Python implementation evaluates golden right-hand sides. Differences from the reference implementation arise only from libm.
- EX-8 **Automatic differentiation** (author's decision). Operators requiring derivatives (e.g. `fsolve`, `fmincon`, `ode15s`) MUST use forward-mode automatic differentiation of expressions to obtain derivatives accurate to rounding error and MUST NOT use finite differences.
  - The value component matches EX-4 evaluation bit for bit.
  - At nondifferentiable points use abs′(0) = 0 and sign′ = 0. For min and max take the derivative of the selected argument, choosing the first on ties. For a power x^c with constant exponent, use c·x^(c−1).
  - All operators requiring derivatives share the reference implementation in `aeoi-numeric::expr::eval_grad` (11.5 RI-1).
  - The conformance runner (a test tool) evaluates the suite's own expressions using Python. EX-7 applies to the implementation under test and exempts the runner.

<a id="sec-4"></a>

## 4. Result envelope and trust metadata

| Check first | Action |
|---|---|
| `status=error` | Stop reading the result. Handle `error` under [Chapter 5](#sec-5) |
| Success with `dry_run=true` | Read `estimate`. There is no computed result or receipt |
| Success outside a dry run | Check `warnings`, `receipt.evidence.claim` and `unreliable` before deciding which fields to use |

| `claim` | Meaning for callers |
|---|---|
| `unverified` | A postcondition failed. Inspect `failed`. Do not cite or reuse fields listed in `unreliable` |
| `unchecked` | No postconditions were declared, so no check outcome is available |
| `spot_checked` | All applicable checks passed. At least one was sampled. Report the sampling scope |
| `verified` | All applicable checks passed and none were sampled. Method assumptions and the scope of checks still apply |

Assess execution status, evidence for the individual result, the operator version's [accuracy grade](#sec-7-3) and the implementation's [conformance level](#sec-9-1) separately. In this chapter success means `ok` or `ok_with_warnings`.

<a id="sec-4-1"></a>

### 4.1 Rules

- E-1 Every call, successful or otherwise, MUST return an envelope conforming to `schemas/envelope.schema.json`.
- E-2 `status` ∈ `ok` | `ok_with_warnings` | `error`. A failed call is always `error` and may still carry `warnings` for diagnosis. When a call succeeds and `warnings` is nonempty, `status` MUST be `ok_with_warnings`. On `error`, `result` MUST be `null`.
- E-3 A success envelope outside a dry run MUST include non-null `trust` and `reproducibility`. In an error envelope both MAY be `null` (expressed by `allOf` conditions in the schema).
- E-4 Fields of `trust`

| Field | Requirement | Contents |
|---|---|---|
| `convergence` | MUST | `applicable` and, for iterative algorithms, `converged`, `iterations`, `criterion`, `final_value` |
| `residual` | MUST if the algorithm has a natural residual | E.g. CARE residual or endpoint consistency discrepancy for a step response |
| `condition` | SHOULD | Key condition numbers or estimates and distance to singularity or loss of controllability |
| `error_estimate` | MUST (nullable) | Error estimate and `basis`. If no estimate is available, implementations MUST supply explicit JSON `null`. Omitting the key violates the envelope schema and fails conformance under CF-8. This clause and the envelope schema apply to all operators without requiring repetition in each profile. |
| `checks` | SHOULD | Postcondition checks. Each value is a JSON boolean, or JSON `null` for “not applicable” only when the manifest lists the name in `receipt.na_allowed` and the Chapter 10 profile specifies when it does not apply. Never substitute a constant true for inapplicability (E-11). Put numerical diagnostics in `residual`/`condition` |
| `accuracy_grade` | MUST | Accuracy grade A/B/C/U for this version (Chapter 7) |
| `credentials` | L3 MUST, otherwise MAY be `null` | URI of verification credentials |
| `derived` | MAY | Useful by-products of computation for the agent (poles, DC gain, actual `dt`) |

#### Errors and diagnostics

- E-5 Avoid overstating error estimates. For a heuristic estimate, `basis` MUST state that the bound is nonrigorous. If no estimate exists, implementations MUST write `null` and MUST NOT invent a number.
- E-6 `trust_level: "summary"` (default) returns only the fields above. `"full"` MAY add arrays of pointwise diagnostics.
- E-7 Each `warnings[]` element contains `code` (`W.<CATEGORY>.<NAME>`), `message`, `path` (JSON Pointer) and optional `details` and `remediation`. The operator MUST declare every warning code it can emit in the manifest's `warnings[]`.
- E-7a **Framework codes.** Codes emitted by the framework (currently only `W.EVIDENCE.POSTCONDITION_FAILED`) are registered centrally in 5.1. Individual manifests need not repeat them in `warnings[]`. The “MUST declare” requirement in E-7 covers only operator-generated codes.

#### Return format and dry runs

- E-8 MCP returns the envelope in `structuredContent`. The `content` field MUST include a brief text summary (status, accuracy grade, list of warnings) and SHOULD also include the envelope as JSON text for clients that do not read `structuredContent`.
- E-9 **Dry run.** With `exec.dry_run = true`, the operator stops after all validation (schema, semantics, size limits) and returns `dry_run: true`, `result: null` and `estimate` (e.g. grid point count and estimated flops). Do not perform the main computation. The envelope field `dry_run` is required.
- E-10 **Output encoding.** See L-5.

#### Evidence and field usability

- E-11 **Postconditions and evidence.** Outside dry runs, a success envelope's `receipt.evidence.claim` can only be `verified` (all applicable `trust.checks` listed in the manifest's `receipt.postconditions` are true and at least one is applicable), `spot_checked` (all pass in that sense but at least one check is sampled, E-12, added in v0.3.6), `unchecked` (the operator declares no postconditions, or none of those declared applies to this result, so nothing was checked) or `unverified`. If a declared postcondition is false or missing, the framework MUST append `W.EVIDENCE.POSTCONDITION_FAILED` (making `status` equal to `ok_with_warnings`) and set the claim to `unverified`. JSON `null` means “not applicable” only if the name appears in `receipt.na_allowed` and the profile states when it does not apply. It counts as neither a failure nor a true value. An unlisted `null` is a missing check and fails. Never use constant true to represent inapplicability. `ok` alone means only that computation completed. Downstream consumers (including LLMs) may say “verified” only for `verified`. Checks describing properties of the problem alone (e.g. `asymptotically_stable` or asymmetry before symmetrization) MUST NOT be postconditions because this could misclassify valid results.
- E-11a **Postconditions named in the operator contract form a minimum set.** Every implementation MUST declare all postconditions named in the Chapter 10 profile (e.g. `parseval` and `dft_spot_check` in FT-6) in the manifest's `receipt.postconditions` with the same `coverage`. Implementations MAY add others. Otherwise an implementation could claim `verified` more easily by omitting a check.
- E-11b **Equation solvers MUST include the equation residual as a postcondition.** When an operator solves an equation (Riccati, Lyapunov, linear systems or nonlinear equations), `receipt.postconditions` MUST include a check using the scaled residual and threshold specified in the profile (e.g. `residual_small` in AR-5). If the residual exceeds the threshold for an unusable result, the operator MUST return an error in place of the result. Stability and definiteness checks alone can pass for an incorrect solution. (Added in v0.4.31 after a CARE with indefinite Q and Hamiltonian eigenvalues on the imaginary axis produced X with O(1) residual in the reference implementation. The closed loop was stable, all declared postconditions were true and `claim` was `verified`.) The scaled residual MUST take the form of a backward error (residual norm divided by the sum of the norms of the equation terms) so that thresholds are independent of problem scale. The profile MUST specify the precise terms and norm. Saying “similarly” is inadequate. The original wording “similarly for discrete time” in 10.10 led the second implementation to use a different denominator (LY-1). Unless justified otherwise, use `residual_small` ≤ 1e-8 and report an error above 1e-6. Both thresholds apply to care, dare, kalman, lqr, dlqr and lyap, the v0.4.38 `expm` commutator residual and `lstsq` truncated normal-equation residual, and the v0.4.40 `lsqnonlin` / `lsqcurvefit` stationarity residual ‖Jᵀr‖. (v0.4.34 added residual postconditions for `lqr` (LQ-1), `dlqr` (DL-1) and `lyap` (LY-1, LY-2, including `type = "discrete"`, i.e. `dlyap`).)
- E-11c **Undeclared nonfinite results fail a framework postcondition.** (Added in v0.4.49 because E-11 depended on each operator declaring checks such as `all_finite`. Missing or incorrect checks could send NaN / Inf downstream as `verified`.) The manifest's `receipt.nonfinite_allowed` lists result locations where nonfinite values (`"NaN"`, `"Inf"`, `"-Inf"`) are permitted. Match JSON Pointer prefixes by segment, with `*` matching any one segment. Use the pointer to the typed array itself for `{dtype, data}`. Each entry MUST correspond to a legitimate case documented in the profile, such as infinite margins without a crossover (10.3), DC gain with an integrator (10.55), `extrapolation = nan` (IP-3), statistics with `nanflag = includenan`, or echoed infinite integration limits and bounds. If a success envelope contains a nonfinite result elsewhere, the framework MUST record `result_finite` as false in `receipt.evidence.postconditions` and list it in `failed`, append `W.EVIDENCE.POSTCONDITION_FAILED` with those locations in `details.nonfinite_fields`, merge them into `evidence.unreliable` and set `claim` to `unverified`. The `result_finite` check appears only on failure, preserving the bytes of other receipts. The conformance runner recomputes locations from the response (9.4) independently of the implementation's declaration of observed values. It also reports under this clause when nonfinite values prevent numerical evaluation. A v0.4.49 scan of all golden requests and examples found only legitimate nonfinite values as described above. Accordingly, 24 operators declared `nonfinite_allowed`.
- E-12 **Sampled checks provide spot checks only.** The manifest's `receipt.coverage` declares how much of the result each postcondition covers. `full` (default) evaluates the entire result. `test_points` checks a universally required identity at points fixed by the operator independently of the result, which is obtained through a finite sequence of exact-form operations (e.g. I-9 for composition operators). `sampled` checks only a subset, grid or compressed copy (e.g. `margin` rechecks a frequency grid for missed crossovers). Spot checks of iterative residuals, local probes of fitted results and recomputation of only some time steps MUST be marked sampled, even at predetermined points. A claim about a specified single point alone may be marked full after checking that point. A verified result has passed the declared checks and carries no global mathematical proof. If all postconditions are true but at least one is `sampled`, the claim MUST be `spot_checked` instead of `verified`. The receipt's `evidence.coverage` copies the complete mapping (defaulting unspecified entries to `full`). Operators declaring no coverage MUST NOT include this field, preserving published receipt bytes. Downsampled binding views (`_downsampled` in F-6) and model-written summaries carry no evidentiary weight. Implementations MUST NOT evaluate postconditions on them. In v0.3.6, `margin.grid_audit_clean` and `loopsens.sub_operator_checks` (margins come from `margin`) declared `sampled`. The `response_consistent` checks of `series`/`parallel`/`feedback`/`convert`, `pid.formula_matches` and `loopsens.closed_loop_identity` declared `test_points`.
- E-13 **Failed checks identify unusable fields.** In EngDesign case XG_02, the Krylov controllability matrix for a system of order 7 had numerical rank 4 while the PBH test found full rank. The `pbh_agrees_ctrb` check was false and the claim correctly read `unverified`. However, the envelope did not identify unusable fields. The model saw only a sampled matrix, and `rank`, `full_rank` and `minimal` looked normal. The manifest's `receipt.guards` maps each postcondition to the result fields it protects (JSON Pointers). When a check fails, the receipt's `evidence.unreliable` MUST list those fields without duplicates, in ascending order of the UTF-8 bytes of the pointer as encoded by RFC 6901. The `W.EVIDENCE.POSTCONDITION_FAILED` message and `details.unreliable` give the same list. The binding MUST present it to the model as `unreliable_fields`. The system prompt MUST prohibit citing these fields or basing subsequent steps on them. In v0.3.6, `pbh_agrees_ctrb` for `ctrb_obsv` guards `/ctrb/rank`, `/ctrb/full_rank` and `/minimal` (analogously for obsv). For composition operators, `response_consistent` guards `/system`. See the manifest for `loopsens`.

<a id="sec-4-2"></a>

### 4.2 Envelope examples

The [full schema](schemas/envelope.schema.json) defines all three paths. Compare the [success envelope](examples/control.design.lqr/response.success.json) and [error envelope](examples/control.design.lqr/response.error.json) for the same operator to see the fields and null values. See §4.1 E-9 for dry runs.

<a id="sec-4-3"></a>

### 4.3 Result Receipt

Every success envelope outside a dry run includes a `receipt` (`schemas/envelope.schema.json#/$defs/Receipt`). Error and dry-run envelopes set it to `null`. The receipt answers four questions about **the method used, its assumptions, the degree of exactness and the evidence for correctness** and supplies fingerprints for offline verification. The design draws on the idea of verifiable results in bicmath (nikoma, MIT) and the principle of requiring evidence before claiming success in matlab-mcp-extensions (zws20070309). No code was copied.

- R-1 **Static information comes from the manifest.** The manifest adds `receipt { method_id, assumptions[], exactness {class, bound_kind}, postconditions[] }` (`schemas/manifest.schema.json`). Each `assumptions[].enforced_by` identifies who enforces the assumption. Options are `validation`, `error:<code>` (the operator returns that error on violation), `warning:<code>`, `check:<key>` or `caller` (caller responsibility, unchecked by the operator, e.g. “model entered correctly” or “ts supplied by the user”). The reference validator checks that the manifest declares every `error:`/`warning:` code. The optional string array `receipt.na_allowed` lists postconditions that may take JSON `null` (“not applicable”) in `trust.checks` (E-11). For unlisted names, `null` counts as missing. The optional JSON Pointer array `receipt.nonfinite_allowed` (v0.4.49) lists result locations that allow nonfinite values (E-11c).
- R-2 **Exactness class.** `exactness.class` ∈ `exact` (no rounding for the given f64 inputs), `correctly_rounded` (the correctly rounded true value, requiring proof), `approximate`. `bound_kind` ∈ `rigorous` (rigorous upper bound), `a_priori`, `a_posteriori_heuristic`, `none`. The `bound` object copies the numerical fields of `trust.error_estimate`, excluding non-error fields such as `info_*` and `worst_*`. Without numerical values, set `bound_kind` to `none_reported`. Each method declares its own class. For example, the default method of `stats.describe.histcounts` declares `exact`. Even though `lqr` 0.3.0 had a measured error against 50-digit reference values of 0 (10.3), it lacks proof and MUST NOT claim `correctly_rounded`.
- R-3 **Fingerprints** use RFC 8785 JCS canonicalization followed by SHA-256.
  - `fingerprint.request = H({operator, version, input_hash})`. Input canonicalization is exact (P-2 uses shortest round-trip numbers, content digests for arrays and top-level defaults filled under H-1). The fingerprint is identical across platforms and builds, independently of input/output encoding (json/b64/ref) and whether the caller explicitly supplied top-level defaults.
  - `fingerprint.result = H({request, output_hash})`. It matches only for bitwise-identical results. For `bitwise` operators, the fingerprint MUST match across all machines for a given build and input (M-7a). Operators declaring `platform_bitwise` guarantee a match only on the same build and platform (P-7). Across platforms only bitwise-identical results match.
  - Rationale. Including the platform or build in the result fingerprint would preclude cross-platform verification. An input fingerprint alone would fail to detect result changes. The two layers provide stable identifiers for the problem and its answer. R-5 supplies tolerance comparisons across platforms when `bitwise` is undeclared. Store `build` and `platform` in `replay` and exclude them from fingerprints.
- R-4 `evidence` records `claim` (E-11/E-12), postcondition values and failed checks, convergence information for iterative algorithms, `accuracy_grade`, `tolerance_class`, `credentials` and, since v0.3.6, optional `coverage` (E-12) and `unreliable` (E-13). The manifest's `receipt` adds optional `coverage` (postcondition → `full`|`test_points`|`sampled`) and `guards` (postcondition → JSON Pointer array).
- R-5 **Replay verification.** `verify(operator, arguments, envelope|receipt)` reruns the request and compares results. The `verdict` values are as follows.
  - `request_mismatch` means the recomputed request fingerprint differs (inputs or operator version differ from those recorded).
  - `bitwise_match` means the result fingerprints match and rehashing the envelope's `result` yields the receipt's `output_hash`. A rehash discrepancy yields `result_tampered` (result changed after issuance).
  - `determinism_mismatch` means the result fingerprints differ even though the operator declared `bitwise` (any platform), or declared `platform_bitwise` and replay used the original build and platform (P-7). Even if a tolerance comparison would pass, the verdict MUST remain `determinism_mismatch`. Do not downgrade it to `tolerance_match`.
  - `tolerance_match` / `mismatch` apply when result fingerprints differ and the preceding rule does not apply. Compare each top-level output field using the operator's tolerance class (7.2, T1 1e-12, T2 1e-10, T3 1e-9, T4/T5 1e-6). Use the relative norm test ‖Δ‖∞ ≤ rtol·‖x‖∞, with a threshold of 1e-14·‖·‖∞ of the entire result for near-zero fields. Strings, booleans, keys and array lengths must match exactly. This rule covers cross-platform `platform_bitwise` replay. A receipt alone (without a result) precludes tolerance comparison and yields `mismatch`.
  - For error envelopes, compare error codes to obtain `error_reproduced` / `status_mismatch`.
  - For operators with nonunique solutions (K for multi-input `place`), a cross-platform `mismatch` need not imply an error. Compare invariants instead (V-5a, achieved closed-loop poles). The current verify implementation does not perform this substitution.
- R-6 **Entry points.** The reference implementation in `aeoi_core::receipt::verify` is available through the MCP tool `aeoi_verify` (arguments `operator`, `arguments`, `envelope`, read-only and idempotent), the CLI `aeoi-call verify <operator> <request.json> <envelope.json>` (exit code 0 on success), wasm exports `verify` / `verify_tool_call`, and the replay verification button for each tool call in the web trace panel (local version uses `POST /api/verify`, browser version replays in wasm).
- R-7 **Presentation to LLMs.** The binding returns a short receipt to the model (`claim`, `failed_postconditions`, `exactness`, `unchecked_assumptions` for assumptions with `enforced_by: "caller"`, `method`, `fingerprint`). The system prompt requires the model to say “verified” only for `verified`, say only “spot checks passed” for `spot_checked`, disclose the absence of independent a posteriori checks for `unchecked`, avoid claiming success for `unverified` and confirm `unchecked_assumptions` before answering. Since v0.3.6, the short form also includes `coverage` when any entry differs from `full`, `unreliable_fields` and an instruction prohibiting citation of these fields (E-13). When any returned array is sampled, the short form includes a `result_view` object with `downsampled_arrays` and `note` giving the count of sampled arrays and the limitations of the view.
- R-8 A receipt lets anyone replay a computation and verify that the given inputs produce the recorded result for the specified operator version. It does not authenticate who performed the computation. Where provenance authentication is required, add a CI signature under V-8 to the receipt or entire envelope.
- R-9 **Method selection.** A request containing `exec.method_policy` adds `method_selection` to the receipt (3.14 MS-7). Replay uses `require: [used]` and returns the verdict `method_unavailable` when the environment lacks that method (MS-9). Excluding `exec` from `input_hash` (P-2) makes `fingerprint.request` independent of policy.

Example receipt excerpted from the `control.design.lqr` sample response

```json
{
  "format": "aeoi-receipt/1",
  "method": { "id": "aeoi:lqr:sign-function+kform-newton-kleinman-dot2", "routine": "lqr::solve_care (…)", "provenance": "aeoi://operators/control.design.lqr/0.3.0/manifest#/provenance" },
  "assumptions": [ { "id": "stabilizable", "statement": "(A,B) is stabilizable", "enforced_by": "error:E.DOMAIN.NOT_STABILIZABLE" },
                   { "id": "model", "statement": "A, B, Q, R, N accurately describe the design problem (consistent units, row-major)", "enforced_by": "caller" } ],
  "exactness": { "class": "approximate", "bound_kind": "a_posteriori_heuristic", "bound": { "S_abs_fro": 8.5e-16, "S_rel": 3.0e-16 }, "basis": "First-order a posteriori estimate … nonrigorous upper bound" },
  "evidence": { "claim": "verified", "postconditions": { "S_psd": true, "closed_loop_stable": true }, "failed": [], "convergence": { "converged": true, "iterations": 3 }, "accuracy_grade": "B", "tolerance_class": "T2", "credentials": null },
  "fingerprint": { "request": "sha256:f5d755e5…", "result": "sha256:041eafec…", "output_hash": "sha256:7c9bd47e…", "scheme": "request = sha256(JCS({operator, version, input_hash})); result = sha256(JCS({request, output_hash}))" },
  "replay": { "build": "aeoi-control 0.3.0+nogit nalgebra-0.33 rustc-1.85", "platform": "x86_64-linux", "verify": { "mcp_tool": "aeoi_verify", "cli": "aeoi-call verify …", "wasm": "verify(operator, request, envelope)" } }
}
```

<a id="sec-4-4"></a>

### 4.4 Provenance and trust in multi-step computations (optional extension)

`aeoi-composition/1` combines multiple `aeoi/0.4` calls. Discover `aeoi_compose` via MCP `tools/list` (`_meta["aeoi/kind"]="composition"`). This section applies only to hosts offering the extension. Ordinary operators, individual receipts and the unverified `lineage` of I-3 retain their semantics. Given an isolated number, the host cannot tell whether it came from a prior call.

The [plan schema](schemas/composition.schema.json) and [result schema](schemas/composition-result.schema.json) are also available as resources `aeoi://schemas/composition/1` and `aeoi://schemas/composition-result/1`. A plan contains 1–16 `steps`. Each specifies an operator ID `operator`, an input template `arguments` and up to 32 `bindings`. The following binding uses the state feedback gain designed in step 0 for the continuous-time step response in step 1.

```json
{"source":0,"from":"/K","to":"/system/A","transform":"lqr_closed_loop"}
```

- CP-1 **Execution order.** The host MUST execute only operators in the currently visible set. Steps run in order, numbered from 0, and source can refer only to completed steps. Reject forward references, recursive composition, failed calls and dry runs without result receipts. The host uses receipts from the current execution. Plans accept no external envelopes, claims or trust switches.
- CP-2 **Field binding.** Both from and to are nonempty JSON Pointers (RFC 6901), relative to the upstream result and downstream arguments respectively. The host MUST reject missing or null sources, non-null or missing targets, and targets within the same step that coincide or overlap as ancestor and descendant. The default `copy` passes the value unchanged. Validate the completed target input as usual. Address array fields according to their actual encoding.
- CP-3 **Field protection.** When from matches any upstream `receipt.evidence.unreliable` pointer or is its ancestor or descendant, the host MUST block use before calling the downstream operator unless the independent recheck in CP-4 succeeds. If the upstream local claim is unverified and any failed check has no protected scope (undeclared or empty), protect the entire result. A narrower scope on another failed check does not lift this.
- CP-4 **Independent recheck.** The host MUST perform the recheck and record the check, basis, exact scope, coverage and outcome in the dependency's recheck. Stop immediately on failure. The first version supports only `pde_fixed_boundary`. For /u/data/i returned by pdepe, identify left and right endpoints in row-major order. The corresponding boundary must be of type value and its expression a finite numeric literal exactly equal to the scalar. Full coverage applies only to that scalar. This cannot authorize adjacent points, the entire solution or dynamic expressions. The original receipt stays unchanged.
- CP-5 **Propagation.** Each step MUST preserve its local envelope and take the weakest claim in ascending order of strength (unverified, unchecked, spot_checked, verified). The input_claim is the weakest effective_claim across dependencies, with verified as the reduction identity for no dependencies. A dependency normally inherits its source step's effective_claim, which CP-8 may lower further. A successful independent recheck substitutes the source step's input_claim only for the rechecked field, preserving earlier dependency restrictions. The step's effective_claim is the weaker of the input and local claims. The top level reports the last step's effective_claim. The status=ok flag indicates only plan completion. Inspect evidence and warnings before using results.
- CP-6 **Closed-loop transformation.** `lqr_closed_loop` MUST combine only /K from control.design.lqr with its inputs A and B to form A−BK and write it to /system/A of control.lti.step. The target is ss with ts=0. The reference implementation avoids rereading external matrix files for this transformation. The caller supplies target B, C, D and the time axis. The [example](examples/control.design.lqr/compose.step.json) uses the original B as target B, applies external input through u=−Kx+v and outputs the first state. The 17 samples are compared with an independent Riccati solution and augmented matrix exponential.
- CP-7 **Replay.** Each dependency MUST record the source step and operator, request and result fingerprints of the source receipt, source_chain, from, to, transform, source claim, propagated outcome, recheck record (null if absent) and value_hash of the actual assigned value. If expected_result is specified, check the source result fingerprint before passing the value. If top-level expected_chain is specified, check the composition fingerprint after plan completion. Return source_mismatch or chain_mismatch for a discrepancy. Distinct sources remain distinguishable even when target values coincide.
- CP-8 **Accuracy target.** When the source step's arguments contain `target_relative_error` and from equals the assessed `field` (4.6) or is its ancestor or descendant, the host MUST check the verdict after CP-3 and before calling the downstream operator. On `violated`, block and return accuracy_violated. On `inconclusive`, continue, but the effective_claim of that dependency is at most unchecked. Treat a missing assessment as `inconclusive` for the entire result. `satisfied` neither raises a claim nor lifts CP-3. Steps without a target are unaffected. If lower accuracy is sufficient, change the target and run again. Never rewrite the original verdict.
- CP-9 **Notices.** If any completed step has warnings, or has a target whose verdict is not `satisfied`, both successful and failed results MUST list it in step order in the top-level `notices` with step, operator, the deduplicated warning codes in warnings, and accuracy (violated, inconclusive or missing) for an unmet target. Omit the field when there is no such step. It is derived from the step envelopes, stays outside chain and does not change any claim.

A dependency may include unit_transfer. The scale record contains source, target and factor. The state_basis record contains the ordered state units at both ends and factors. Compute value_hash on the converted value. For fields in the same conversion group, copy supports the following fields, including whole numeric arrays and indexed elements. Original values outside the transformation are left untouched.

| Operator | Readable result fields | Writable arguments fields |
|---|---|---|
| BMD | bmd, bmdl, bmdu, models/i/bmd | dose, mean, sd, response |
| PDEPE | x, t, u/data, time_error_estimate, space_error_estimate | x, t |
| step | t/value/data, y/value/data/i (by output channel) | time/dt, time/t_final (seconds) |

The [dose conversion](examples/stats.doseresponse.bmd/compose.units.json) converts the first step's BMD from mg/kg to ug/kg for use as a dose point in a second simulated dataset. The second dataset takes means from the same Hill curve y=1+5d²/(4+d²), with d in mg/kg and at d=2/7 the mean is y=1.1. The [closed-loop coordinate conversion](examples/control.design.lqr/compose.units.json) changes the first state from meters to centimeters and adjusts the readout matrix by the centimeter-to-meter ratio, keeping the output in meters.

Define H as `sha256:` followed by the digest of the UTF-8 bytes of the JCS serialization (SHA-256 in lowercase hexadecimal). Compute value_hash by applying H directly to the JSON value passed. The step chain is H of the object below. Use request and result fingerprints and the evidence object from the local receipt and preserve binding order in dependencies. The top-level chain is H of `{"format":"aeoi-composition/1","steps":[each step's chain]}`. Replay checks consistency of provenance and evidence. It provides neither signature authentication nor error bounds. Each step can still be replayed independently under R-5.

```text
{format:"aeoi-node/1", request, result, evidence, dependencies, effective_claim}
```

On failure return status=error, error.code, error.step and detail. The steps array retains only completed steps. The step index equals the number completed, or the plan length for a whole-chain mismatch. MCP also sets isError and the CLI returns a nonzero exit code. Compare [blocking by default](examples/pde.parabolic.pdepe/compose.blocked.json) with [rechecking only a fixed boundary](examples/pde.parabolic.pdepe/compose.boundary.json). Both examples preserve the trust claim for the original PDE solution.

<a id="sec-4-5"></a>

### 4.5 Sources and scope of uncertainty

- UN-1 **Categories.** Successful calls to BMD 0.8.0, PDEPE 0.9.0, LQR 0.6.0 and step 0.4.0, and to later versions of each, MUST supply identical records for five categories in trust.uncertainty and receipt.evidence.uncertainty, including every key in the table below. The estimated status denotes an estimate and diagnostic denotes a diagnostic quantity. Both include method and scope relative to result. The not_estimated status gives a reason and means no estimate is available. Never interpret it as zero. Retain the original error_estimate and postconditions. Diagnostics cannot change field protection under E-13. Do not directly sum the five categories.
- UN-2 **Statistical limit conversion.** When a composition plan with explicit units scales /bmd on copy and profile limits are available, unit_transfer.input_statistical MUST apply the same positive factor to each available lower or upper limit, preserving the original model, one-sided confidence level and missing limits. Set scope to the target input path. Uncertainty in the downstream result still comes from its own solution. For other nonlinear dependencies retain only provenance evidence, without deriving downstream error bounds from upstream estimates.

| Category | Reporting scope and limitations |
|---|---|
| numerical | The first-order LQR estimate applies only to the Frobenius norm of S in input coordinates. It cannot be applied to K. The absolute error estimate for step response y is heuristic. Mixed units lack a common absolute scale. |
| discretization | PDEPE reports temporal and spatial refinement differences separately in the units of u. These differences are not error bounds. The step time-grid diagnostic covers time metrics in info, measured in s. |
| measurement | All four operators report not_estimated because they lack instrument calibration or measurement noise models. Sample standard deviations include other sources of variation. |
| statistical | Conditional profile likelihood limits for BMD are individually one-sided. Retain model name and confidence level. Do not label two one-sided 95% limits as a two-sided 95% interval. |
| model | If at least two successfully fitted models pass LOF and have finite BMDs, report the count and range of these candidate values. This indicates sensitivity to selection and has no probabilistic interpretation. |

<a id="sec-4-6"></a>

### 4.6 Accuracy targets and three verdicts (optional extension)

- AC-1 **Request**. An operator supporting this extension MUST declare an optional nonnegative finite binary64 field `target_relative_error` in its input schema. Return `trust.error_estimate.accuracy_assessment` only for a successful computation with a target. Omission preserves existing semantics. Unsupported operators reject unknown fields under F-3. Servers advertise request and envelope features under 8.6. Check each operator's input schema for support.
- AC-2 **Scope**. The assessment MUST conform to [AccuracyAssessment](schemas/envelope.schema.json#/$defs/AccuracyAssessment) and echo the target unchanged. The `field` is a JSON Pointer relative to result and `input_basis` is `binary64`. Each contract defines a metric, reference, zero convention and resource limits. Matrices use `norm` = `matrix_1` for relative matrix 1-norm error. Values matched with multiplicities use `metric` = `per_value_relative_with_multiplicity` and `scope` = `values_only`. The two metrics are mutually exclusive.
- AC-3 **Verdict**. Implementations MUST return `satisfied` only for proven error at or below target, `violated` only for proven excess and `inconclusive` otherwise. Supply a `verification` method for the first two and a `reason` for the third. Equality passes. A first-order estimate alone, an upper bound above target or a resource limit cannot establish failure. The display value `relative_error_rounded` does not decide the verdict.
- AC-4 **Action**. The `recommended_action` values MUST be `check_other_guards`, `reject` and `independent_verification` respectively. Give this assessment priority only for its field and target. Preserve E-13 guards, warnings and receipt.evidence. Meeting a target does not authorize unconditional use. Composition plans carry out these actions under CP-8. Insufficient evidence calls for independent verification and does not imply error. The verdict neither changes CF-6 tolerances nor covers measurement or model uncertainty.

Initial bindings are [LS-8](profiles/10.19-linsolve.md), [EG-8](profiles/10.22-eig.md), [SV-8](profiles/10.23-svd.md), [RT-9](profiles/10.34-roots.md), [IV-7](profiles/10.35-inv.md) and [LM-7](profiles/10.58-lstsq.md). The first control binding is [PZ-1](profiles/10.05-poles_zeros.md). Poles meeting a target do not establish the stability decision (PZ-2). [Complete example](examples/linalg.matrix.inv/response.accuracy.json).

<a id="sec-5"></a>

## 5. Structured errors

<a id="sec-5-1"></a>

### 5.1 Error code categories

Codes have the form `E.<CATEGORY>.<NAME>`. There are 5 fixed categories. The registry manages each `NAME` centrally. An operator MUST list every error code it can return in its manifest's `errors[]` (the reference implementation asserts this on every call in parity tests).

| Category | When to use | Default `retryable` | Registered codes (v0.3 additions in bold) |
|---|---|---|---|
| `VALIDATION` | Input violates the schema or semantic constraints | true (change the input) | `SCHEMA`, `SHAPE`, `DTYPE`, `RANGE`, `NON_FINITE`, `NOT_SYMMETRIC`, `NOT_CONJUGATE`, `ZERO_DENOMINATOR`, `GRID`, `SPARSE_STRUCTURE`, `DIGEST_MISMATCH`, `REF_UNSUPPORTED`, `REF_FORBIDDEN`, **`OPTION_CONFLICT`**, **`RANK_DEFICIENT`**, **`UNGROUNDED_INPUT`** (v0.3.1, binding), **`METHOD_UNAVAILABLE`**, `EXPRESSION` (v0.4.8, 3.15) |
| `DOMAIN` | Input is valid but the mathematical problem has no solution or does not apply | Depends on the case | `IMPROPER_SYSTEM`, **`ZERO_ENERGY`**, `NOT_STABILIZABLE`, `R_NOT_POSITIVE_DEFINITE`, `WEIGHT_NOT_PSD`, `HAMILTONIAN_IMAG_AXIS_EIG`, `ABOVE_NYQUIST`, **`MIMO_NOT_SUPPORTED`**, **`DEGENERATE_SYSTEM`**, **`NOT_CONTINUOUS`**, **`NOT_DISCRETE`**, **`NOT_CONTROLLABLE`**, **`POLE_MULTIPLICITY`**, **`LYAP_SINGULAR`**, **`SYMPLECTIC_UNIT_CIRCLE_EIG`**, `UNDERDETERMINED`, `EXTRAPOLATION_REQUIRED`, `NO_SIGN_CHANGE`, `INFEASIBLE`, `UNBOUNDED`, `ZERO_POLYNOMIAL`, `NOT_POSITIVE_DEFINITE`, `NO_STEADY_STATE`, **`NO_SQUARE_ROOT`**, **`NO_LOGARITHM`**, **`NO_REAL_CONTINUOUS_EQUIVALENT`**, **`NONMINIMAL_REALIZATION`** (v0.4.62/64), **`INSUFFICIENT_DATA`**, **`NO_ADEQUATE_MODEL`**, **`BMD_NOT_FOUND`** (v0.5.3, 10.97) |
| `NUMERICAL` | The problem is solvable in principle but computation fails or is unreliable | true (regularize, relax constraints or change algorithms) | `SINGULAR`, `NO_CONVERGENCE`, `OVERFLOW`, `POLE_ON_GRID`, `NON_FINITE_EVALUATION`, `STEP_SIZE_TOO_SMALL`, `LOCAL_MINIMUM` |
| `RESOURCE` | Timeout, size limit or cancellation | true | `TIMEOUT`, `INPUT_TOO_LARGE`, `COMPUTE_LIMIT`, `OUTPUT_TOO_LARGE` |
| `INTERNAL` | Implementation defect or backend exception | false (one unchanged retry permitted) | `PANIC` (`BACKEND` and `INVARIANT_VIOLATED` are reserved and unused by v0.2 operators) |

Registered warnings (v0.3.3 added the framework-level `W.EVIDENCE.POSTCONDITION_FAILED`, see E-7a and E-11) include `W.NUMERICAL.{NEAR_POLE, ZERO_ON_GRID, RANK_DEFICIENT_DATA, ILL_CONDITIONED, LARGE_RESIDUAL, NEAR_UNCONTROLLABLE, **RANK_AMBIGUOUS, CROSSING_RECOVERED, PLACEMENT_INACCURATE, CONVERSION_DISCREPANCY**, STIFF_PROBLEM, DET_NOT_SIGNIFICANT, DET_OUT_OF_RANGE, ZERO_PIVOT, **MAX_SQUARE_ROOTS**}`, `W.DOMAIN.{BRACKET_SEARCHED, UNSTABLE_SYSTEM, NOT_SETTLED, INFINITE_DC_GAIN, ZERO_DC_GAIN, **UNDEFINED_DC_GAIN, NONMINIMAL_REALIZATION, REALIZATION_DEPENDENT, GRAMIAN_UNDEFINED, CLOSED_LOOP_UNSTABLE, DIRECT_FEEDTHROUGH_IGNORED, ZERO_VARIANCE**, NO_CONSTANT, SADDLE_POINT, **MATRIX_SINGULAR, NON_PRINCIPAL_BRANCH**}`, `W.ACCURACY.{GRID_TOO_COARSE, AUTO_GRID, **ALIASING**, EXTRAPOLATED, CLUSTERED_ROOTS, BETTER_POINT_FOUND, WIDTH_CLIPPED}`, `W.VALIDATION.{LEADING_ZEROS_STRIPPED, SYMMETRIZED, ORDER_INCREMENTED, INITIAL_CLAMPED}`, `W.PERFORMANCE.SPARSE_DENSIFIED` (bold indicates v0.3 additions). v0.5.3 added `W.DOMAIN.{MODEL_FAILED, BMD_NOT_FOUND, BMDL_NOT_BRACKETED, BMD_OUTSIDE_DOSE_RANGE, PARAMETER_ON_BOUND}` (10.97).

v0.3.1 introduced `UNGROUNDED_INPUT`. The LLM binding returns this code when an input marked `x-aeoi-provenance: "user"` lacks support in the user's own words (F-5(c)), with `retryable: true`. Since v0.4.30, if a unique span of the user's text matches the parameter value, remediation MUST provide a `modify_input` patch to rewrite `_user_quote` without asking the user first. Otherwise list `details.candidate_spans` and include `ask_user`. The v0.3 additions have the following meanings. `OPTION_CONFLICT` indicates incompatible options (§3.10 O-2). `RANK_DEFICIENT` means the input matrix lacks full column rank (B in `place`). `MIMO_NOT_SUPPORTED` means the operator or representation only supports SISO (R-8, `margin`). `DEGENERATE_SYSTEM` means the system matrix lacks full normal rank, leaving zeros undefined (R-9). `NOT_CONTINUOUS` means a discrete system was supplied where a continuous one is required (`c2d`). `NOT_CONTROLLABLE` means uncontrollable modes preclude arbitrary pole placement (`place`), whereas `NOT_STABILIZABLE` concerns only unstable modes. `POLE_MULTIPLICITY` means the requested pole multiplicity exceeds the number of inputs m. `LYAP_SINGULAR` indicates a singular Lyapunov equation (continuous λᵢ + λ̄ⱼ ≈ 0, discrete λᵢλ̄ⱼ ≈ 1). `SYMPLECTIC_UNIT_CIRCLE_EIG` means the DARE symplectic pencil has eigenvalues on the unit circle (Q does not observe those modes). These are all `DOMAIN` or `VALIDATION` errors. Tuning numerical parameters cannot fix them (X-1).

v0.4.10 introduced `UNDERDETERMINED` for fewer equations than unknowns, with no unique solution (LS-1), and `EXTRAPOLATION_REQUIRED` for queries outside the data range without a caller-specified policy (IP-3). The warning `W.ACCURACY.EXTRAPOLATED` flags extrapolated values in the result.

v0.4.13 introduced `NO_SIGN_CHANGE` for equal signs at the bracket endpoints or failure to find a sign change from x0 (FZ-1), and `LOCAL_MINIMUM` when iteration stops at a local residual minimum without reaching a root (FS-4). The warning `W.DOMAIN.BRACKET_SEARCHED` means the solver found the bracket by searching from x0, so the root may differ from the intended one. v0.4.14 introduced `INFEASIBLE` when no solution satisfies the constraints (linear programming or bounds) and `UNBOUNDED` when the objective has no lower bound on the feasible set.

v0.4.8 introduced `E.VALIDATION.EXPRESSION` (static expression errors, 3.15 EX-6), `E.NUMERICAL.NON_FINITE_EVALUATION` (the model evaluates to NaN/Inf at a point), `E.NUMERICAL.STEP_SIZE_TOO_SMALL` (adaptive step size reaches its lower limit) and `W.NUMERICAL.STIFF_PROBLEM`. See 10.18 OD-6 and OD-7.

v0.4 introduced `METHOD_UNAVAILABLE`. The operator returns it (3.14 MS-6) when no registered method satisfies the hard constraints in `exec.method_policy`. With `retryable: true`, the remedy is to change the policy or ask the user. The 5 categories are fixed, so this falls under `VALIDATION` (changing the input can resolve it). There is no separate `METHOD` category.

v0.4.31 introduced `E.DOMAIN.NOT_DETECTABLE` ((C, A) is undetectable, so no steady-state estimator exists, KF-5, dual to `NOT_STABILIZABLE`), `E.DOMAIN.COVARIANCE_NOT_PSD` (the supplied noise covariance [[Qn, Nn], [Nnᵀ, Rn]] is not positive semidefinite, KF-3) and the warning `W.NUMERICAL.NEAR_UNDETECTABLE` (near loss of detectability, dual to `NEAR_UNCONTROLLABLE`). Operators that solve a transformed problem MUST map error codes and paths back to their own inputs (KF-6).

v0.4.54 introduced the warning `W.NUMERICAL.RANK_DEFICIENT_DATA`. The numerical column rank of the data matrix is less than the number of extractable principal components. The trailing components are rounding noise (10.82 PC-4).

v0.4.55 introduced `E.DOMAIN.NO_SQUARE_ROOT` (the Schur block for eigenvalue zero is not semisimple and the principal square root does not exist, 10.83 SQ-2, SQ-3) and `E.DOMAIN.NO_LOGARITHM` (a singular matrix has no finite logarithm, 10.84 LG-3). Warnings include `W.DOMAIN.MATRIX_SINGULAR` (zero eigenvalue in sqrtm, 10.83 SQ-3), `W.DOMAIN.NON_PRINCIPAL_BRANCH` (an eigenvalue on the negative real axis in logm leads to a nonprincipal logarithm on the upper branch, 10.84 LG-3) and `W.NUMERICAL.MAX_SQUARE_ROOTS` (inverse scaling and squaring in logm reaches the limit of 100 square roots, 10.84 LG-2).

v0.4.62 introduced `E.DOMAIN.NONMINIMAL_REALIZATION`. The state-space realization is nonminimal if the SVD numerical rank of the controllability or observability matrix is below n. `balreal` requires minimality because a nonminimal realization has Hankel singular values equal to 0 and a singular balancing transformation (10.90 BL-4). With `retryable: true`, first reduce to a minimal realization.

v0.4.64 introduced `E.DOMAIN.NOT_DISCRETE` when a continuous system is supplied where a discrete one is required (`system.ts = 0` in `d2c`, `retryable: true`, confirm the sampling period or use `c2d`, 10.92 D2-1). It also introduced `E.DOMAIN.NO_REAL_CONTINUOUS_EQUIVALENT`. The zoh / foh methods of `d2c` require `A_d` to have no zero eigenvalues or eigenvalues on the negative real axis so that `logm(A_d)` is a real principal logarithm. Otherwise there is no finite real continuous equivalent under this formulation. MATLAB introduces conjugate pairs or extra states, which this implementation does not emulate (`retryable: true`, try tustin, 10.92 D2-4). The symmetric code `NOT_CONTINUOUS` still means a discrete system was supplied where a continuous one is required (`c2d`), the converse of `NOT_DISCRETE`.

v0.4.36 introduced the warning `W.DOMAIN.NYQUIST_COUNT_UNAVAILABLE`. The Nyquist encirclement count is undefined for closed-loop roots on the stability boundary, a nonregular closed loop or MIMO. The response gives the reason in `details.reason`, returns the curve points as usual and sets count fields to null (10.54 NQ-4, NQ-6).

v0.4.38 introduced `E.NUMERICAL.OVERFLOW`. A result or necessary intermediate value cannot be represented as a finite f64, as when the spectrum in `expm` extends too far into the right half-plane. With `retryable: false`, reducing the scale would change the problem. Never encode overflow as `"Inf"` in the result (10.56 EM-4).

v0.4.43 introduced the warning `W.ACCURACY.WIDTH_CLIPPED`. In `findpeaks`, a half-height line fails to intersect the signal before reaching a higher peak or an endpoint. Measuring only to the base underestimates the width. `details.count` counts affected peaks and `width_clipped` flags each one (10.67 FP-6).

v0.4.44 introduced `E.DOMAIN.ZERO_ENERGY`. Normalized scaling in `xcorr` divides by √(Σx²·Σy²), which is undefined for an all-zero sequence. A patch switches to scale = "none" and requires user confirmation (10.69 XC-4).

v0.4.46 introduced the warning `W.DOMAIN.ZERO_VARIANCE`. When `stats.describe.cov` computes correlations and a variable has variance 0, its correlations are undefined. Its row and column contain NaN and `details.variables` lists the variable indices (10.72 CC-4).

Rules
- X-1 Implementations MUST distinguish `DOMAIN` from `NUMERICAL`. The former tells the agent that parameter tuning cannot fix an ill-posed problem. The latter indicates that a different numerical treatment may work. This is the most important distinction for agents in this specification.
- X-2 Every FFI backend return code MUST map to a specific error code. Implementations MUST NOT report backend errors generically as `INTERNAL.BACKEND` unless classification is genuinely impossible.
- X-3 Rust `panic` MUST be caught by `catch_unwind` and converted to `E.INTERNAL.PANIC`. The FFI boundary MUST NOT allow panics or Fortran exceptions to cross.
- X-4 Marginal numerical success SHOULD return success with `W.NUMERICAL.ILL_CONDITIONED` in place of an error. The threshold MUST appear in the manifest.
- X-4a **Numerical criteria MUST be scale invariant.** Thresholds for tests such as eigenvalues on the imaginary axis or matrix singularity MUST use machine precision u and relevant norms (e.g. `|Re λ| ≤ 10³·u·‖H‖₁`) and MUST NOT use a fixed decimal independent of scale. (The first v0.2 implementation used `1e-8·‖H‖₁`. Parity tests caught a false `HAMILTONIAN_IMAG_AXIS_EIG` on a valid problem with cond(R)=10⁹.) **Added in v0.3.2.** Machine precision alone is insufficient. The norm itself MUST remain free of domination by any arbitrarily scalable block. In `lqr` 0.2.0 the ‖H‖₁ in `10³·u·‖H‖₁` was dominated by ‖BR⁻¹Bᵀ‖, causing a false positive on a well-conditioned decoupled problem with R = diag(1, 1e-12), found by cross-checking with tpt-control. Version 0.3.0 tests H̃ after symplectic diagonal balancing (a state scaling). Proximity to the imaginary axis only raises suspicion. A direct PBH unobservability test confirms it, or the solver checks the closed loop afterward.
- X-4b **Distinguish size errors.** `COMPUTE_LIMIT` (excess work, use a coarser grid) and `OUTPUT_TOO_LARGE` (feasible computation but oversized response, subsample or return only metrics) MUST be separate because their remedies differ.
- X-4c **Operators solving the same mathematical problem MUST agree on existence.** When two operators solve the same equation for certain inputs (`lqr` and `care` with positive semidefinite weights, `dlqr` and `dare`, or `kalman` and its dual `care` / `dare`), if either reports a `DOMAIN` error on those inputs, the other MUST NOT return success. When both succeed, their solutions MUST agree within their respective tolerance classes. Each may rename error codes to match its inputs (KF-6). Models switch between operators (“lqr found no solution, so try care”). Inconsistent decisions can yield a nonexistent “solution” or cause a model to abandon a solvable problem. The reference implementation shares a single solution procedure (`docs/reference-impl.md` RI-1a). The conformance suite has no cross-operator check yet. (Added in v0.4.34.)

<a id="sec-5-2"></a>

### 5.2 Error objects and remediation

The [LQR error envelope](examples/control.design.lqr/response.error.json) identifies `/B` in `error.details.path` and gives the uncontrollable mode and criterion. The caller can locate the input and choose a next step in `error.remediation`. Patches apply to the [original request](examples/control.design.lqr/request.error.json).

#### Remediation and confirmation

- X-5 `remediation[].kind` ∈ `modify_input` (MUST include an RFC 6902 `patch` against the original request arguments), `relax_tolerance`, `regularize`, `call_operator` (MUST specify `operator` and use JSON Pointers in `arguments_from` to reference the original request), `retry_same`, `ask_user`.
- X-6 Any remedy that changes the physical model (editing A/B, changing the system order, adding a filter or changing Q) MUST set `requires_user_confirmation: true`. Remedies affecting only numerical processing or output size (changing grids, subsampling or sorting frequency points) MAY set it to false.
- X-7 Sort `remediation` by preference. It MUST contain at least one entry (use `ask_user` when no other advice is available).
- X-8 `details.path` SHOULD point to the offending input field using a JSON Pointer.
- X-9 `call_operator` MUST reference an existing operator in the same registry. Applying a `modify_input` patch SHOULD yield a valid request. The reference implementation tests successful invocation after patching the `COMPUTE_LIMIT` example for `step`. A patch relaxing a declared tolerance (`relax_tolerance` or a `modify_input` that increases a tolerance field) MUST be offered only if a new call with the patch still satisfies the operator's declared refinement postcondition (`refinement_consistent` for integration, IN-5). Otherwise the operator MUST NOT offer it. The suite checks this under CF-9.

<a id="sec-6"></a>

## 6. Reproducibility

- P-1 **Versions.** The `build` string MUST include the crate version, Git commit (`nogit` outside a repository), versions of major numerical dependencies and compiler version. A change to any item constitutes a different build.
- P-2 **Hashes.** `input_hash` = SHA-256 of the request arguments canonicalized by RFC 8785 JCS after removing `exec`, filling missing top-level `default` values from the operator's input schema (H-1, same scope as 9.4 CF-2) and replacing arrays with content digests per 3.7. Compute `output_hash` analogously on `result`. Floating-point serialization MUST use the JCS ECMAScript number format (shortest round-trip representation).
- P-3 **Threads and BLAS.** A `bitwise` operator MUST run single-threaded or use a deterministic reduction order. BLAS/LAPACK versions and kernels MUST be pinned, and implementations MUST NOT dispatch dynamically at runtime to undeclared kernels. If this cannot be guaranteed, the operator MUST declare `platform_bitwise` and record the dispatch criteria in `reproducibility.cpu_features`. Since v0.4.27 the reference implementation runs single-threaded without runtime dispatch and declares `bitwise` (M-7a) and `blas: "none"`.
- P-4 **Floating-point policy.** Builds MUST NOT enable fast-math optimizations (reassociation, flush-to-zero or approximate reciprocals). Rust disables FMA contraction by default. C/Fortran backends MUST compile with `-ffp-contract=off` or equivalent.
- P-5 **Randomness.** Randomized algorithms MUST be `seeded`, use a fixed PRNG algorithm (ChaCha20 recommended) and echo `seed` in `reproducibility.seed`.
- P-6 **Tolerances.** The manifest MUST specify the operator's internal convergence tolerances, including defaults. Tolerances that callers can override (e.g. `lqr.symmetry_tolerance`) MUST appear in the input schema and be echoed.
- P-7 **Replay.** Two calls with the same `build`, platform (2.1, including `libm`) and `input_hash` MUST produce identical `output_hash` values. CI MUST include same-machine replay tests (in the reference implementation, `deterministic_repeat_calls_bitwise_equal` and regression comparisons of example response `output_hash` values). The three examples also produced identical `output_hash` values across debug and release builds in testing.
- P-8 **No hidden state.** Operators MUST be pure functions. Environment variables, clocks (except for `timing`) and global mutable state may not influence results. File reads are limited to `ref` inputs under 3.6 and constrained by the data root.

<a id="sec-7"></a>

## 7. Verification credentials

<a id="sec-7-1"></a>

### 7.1 Generating and storing golden data

- V-1 Reference sources in priority order are ① MATLAB (licensed ground truth), ② analytical solutions or high-precision computation (e.g. mpmath), ③ open-source implementations such as python-control/scipy and GNU Octave (development comparisons, insufficient on their own for grade A).
- V-2 On MATLAB, run only generation scripts using public APIs (`matlab/gen_golden_<op>.m`), fix `rng(seed)` and record `version`, toolbox versions, `version('-blas')`, `version('-lapack')`, `computer('arch')` and `maxNumCompThreads`. Scripts MUST follow the memory-order rules in Chapter 0.
- V-3 **Storage and identity.** Store files at `golden/<engine>/<op>/<op_version>/<name>.json`. Filenames locate files. Existing names use either full digests or case families with short digests. Case identity uses the full content digest per §9.4 CF-2. Each file MUST include `reference_env` (engine and version). Read that field to determine actual provenance, since directory names alone are insufficient. Golden files MUST reside in version control or an artifact repository and MUST NOT be regenerated in CI.
- V-3a **Golden data versions.** `<op_version>` identifies the operator version at generation time. If an upgrade preserves the input schema and output semantics, the new version MAY reuse golden files in an older version's directory. Reference values are independent of operator version, so maintainers MUST NOT regenerate or rewrite files just to rename a directory. parity.yaml MUST list the actual `golden_store`. Store new cases in the new version's directory. The suite MUST verify each file's operator, operator_version and containing directory and explicitly register the engine directories and historical versions reusable under the current contract. Added in v0.3.6, a MINOR upgrade (G-2) that only **adds** optional input or output fields MAY also reuse an old directory if results for old requests remain bitwise identical in all old fields (reference examples include positional calls to `series`/`feedback` 0.4.0). Cases for new input forms such as named roles SHOULD go in the new directory or be covered by unit tests. High-precision references (V-1 ②) use the engine name `mpmath` and path `golden/mpmath/<op>/<ver>/`. Record the mpmath version, precision in digits and solution method in `reference_env`.
- V-4 Parity tests MUST use explicit inputs (frequency points and time grids) and MUST NOT depend on the reference implementation's automatic grids or selection logic.
- V-5 For nonunique outputs (eigenvectors, state-space realizations or Schur bases), tests MUST compare invariants (eigenvalue sets, transfer functions or projectors). Elementwise comparison is inappropriate.
- V-6 Compare using |x − x_ref| ≤ atol + rtol·|x_ref|. Matrices SHOULD use a norm-based form. In the reference implementation's own parity tests, tolerances for ill-conditioned problems MAY be relaxed as follows. The parity spec MUST document the relaxation and the test report MUST count relaxed cases separately.
  - Condition-number scaling uses `rtol × max(1, κ/10²)` (κ = cond(S) for `lqr`).
  - Error-estimate scaling applies only to the reference implementation's own parity tests. Cross-implementation acceptance strictly prohibits relaxation based on self-reported errors (§9.4 CF-6). The rule `max(class_tol, 10 × trust.error_estimate)` relaxes tolerances only when the operator already reports a large estimated error (e.g. frequencies near poles in `bode`). It also checks for excessive optimism by requiring the actual deviation to fall within 10 times the operator's estimate.
  - **Condition-number scaling for roots and coefficients.** Compare polynomial roots or eigenvalues individually by nearest matching, using tolerance = class_tol × max(1, κᵣ), where κᵣ = Σ|aₖ||r|^{n−k} / (max(1,|r|)·|p′(r)|) is the Wilkinson relative condition number of the reference polynomial. For polynomial coefficients expanded from eigenvalues use tolerance = class_tol × max(1, Π(1+|λᵢ|)/‖p‖₁), a first-order bound for coefficient sensitivity to eigenvalue perturbations. Use κ = Π(1+|p|)/Π|p| for DC gain, κ = cond(I − αA) for Tustin discretization and κ = e^{‖A‖₁·T} for zoh/foh.
- V-5a **Nonunique design results.** Multi-input pole placement admits multiple K matrices. Tests MUST NOT compare K directly with the reference K. Parity tests MUST recompute eig(A − B·K) using **A and B from the reference request** and compare it to the desired poles. Relying on the operator's own `achieved_poles` could make pole placement appear successful even if A was incorrectly supplied in column-major order, masking the memory-order error. Report the ratio of the closed-loop eigenvector matrix condition number to the reference value (scipy YT) for information.
- V-7 Expected error cases MUST compare error codes. Expected warning cases MUST assert the presence of the warning.
- V-9 **Postprocessing reference values** MUST be documented and justified in the parity spec. For example, when python-control (without slycot) uses scipy QZ to compute zeros, it can return infinite generalized eigenvalues as finite numbers of order ~10¹⁶–10¹⁸. The reference generator discards “zeros” with |z| > 10¹⁰·(1+‖[A B; C D]‖_F).
- V-10 **When the reference value itself comes from local optimization** (python-control uses scipy L-BFGS-B to find min|1+G| for discrete `stability_margins`), accept agreement within class tolerance, or a smaller value under test (a better minimum) if the reference agrees with |1+G| reevaluated at the reference frequency (≤ 1e-9) and the gap is ≤ 1e-6. Compare frequencies at optimizer precision (rel 1e-3). Reports MUST flag these rules separately.
- V-11 **Reference values MUST be validated before storage.** Normal termination of a reference engine does not establish that it found the requested solution. Generators MUST check each reference output against criteria independent of the reference engine (equation residuals or defining properties such as stabilization). Cases failing these checks MUST NOT enter the store as expected values. Either discard them and record counts and reasons in the parity spec, or use expected error cases (§7.1 V-7) when the implementation reports an error and the reference likewise has no solution. (Added in v0.4.31 after `scipy.linalg.solve_continuous_are` silently returned nonstabilizing solutions or matrices with O(1) residuals for indefinite Q. Storing those as golden values would penalize implementations that correctly report errors.)

<a id="sec-7-2"></a>

### 7.2 Tolerance classes

| Class | Algorithm type | Default criterion | Notes |
|---|---|---|---|
| T0 | Exact, integer or combinatorial | Exact equality | Rank, order, structural tests |
| T1 | Direct dense linear algebra | rtol 1e-12 (scaled by κ) | Solves, factorizations, multiplication |
| T2 | Matrix functions, eigenvalues, Riccati/Lyapunov, exact LTI discretization | rtol 1e-10 (scaled by κ) | `expm`, `lqr`, `dlqr`, `lyap`, `c2d`, `place`, `poles_zeros`, ZOH `step`/`impulse`, `feedback` (including linear solves for algebraic loops), `stepinfo` trajectories |
| T3 | Frequency response evaluation and derived quantities | Magnitude 1e-9 dB abs, phase 1e-8 deg (mod 360). Margins use rel 1e-9 for GM and crossover frequencies, 1e-8 deg for PM | `bode`, `margin`, `nyquist`, `freqresp` |
| T4 | Variable-step ODE / general simulation | rtol 1e-6, atol 1e-9 or “solver tolerance × 10” | Reference and tested implementation MUST use identical tolerance settings |
| T5 | Iterative optimization | KKT residual ≤ tol, objective rtol 1e-6 | `quadprog` family, NLP |
| T6 | Randomized algorithms | Statistical tests or T1–T5 with a fixed seed | Monte Carlo |

Derived metrics and approximations have no separate tolerance classes (v0.3.5, I-10, A-1). Time metrics in `stepinfo` use T0 as defined on the grid (equal on the same grid). The ≤ dt discrepancy from continuous crossings appears in `time_quantization_s` without increasing T2 rtol. Coefficients for `pade`, `pid`, `series` and `parallel` use direct arithmetic and tolerance class T1. The Padé deviation from e^{−θs} belongs in `approximation`, outside T1.

<a id="sec-7-3"></a>

### 7.3 Accuracy grades

| Grade | Conditions |
|---|---|
| A | All MATLAB golden cases pass (each case family meets or exceeds the manifest count, including boundary, ill-conditioned and error cases), and all invariant checks pass |
| B | All analytical or high-precision references pass, or all open-source references (python-control/Octave) and invariant checks pass. No MATLAB comparison yet |
| C | Invariant or self-consistency checks only |
| U | Unverified (experimental). Production registries MUST NOT expose grade U operators by default |

Grades require supporting credentials (7.4). An implementation without credentials (e.g. a newly written second implementation) MUST report C or U even if it passes the conformance suite. Conformance establishes equivalence to the reference implementation without establishing the accuracy grade itself. Reference operators currently hold grade B and target grade A.

<a id="sec-7-4"></a>

### 7.4 Credential records

The reference implementation's parity tests write `reports/parity-python-control.json` (v0.2 operators) and `reports/parity-python-control-b2.json` (operators added in v0.3). Per operator, these include case and pass counts, maximum error and tolerance for each quantity, statistics per case family, counts of relaxed cases, memory-order regression results, build and cpu_features. These reports supply the raw material for credentials. Formal credentials additionally require MATLAB golden data and a CI signature.

- V-7 Credentials MUST be bound to a `build`. Any backend or numerical dependency upgrade MUST trigger a fresh parity run and new credentials.
- V-8 Credentials SHOULD be signed by CI (e.g. Sigstore). A platform MUST verify the signature before displaying a “verified” badge.

<a id="sec-8"></a>

## 8. MCP mapping and bindings

<a id="sec-8-1"></a>

### 8.1 manifest → MCP tool

| MCP field | Source | Rule |
|---|---|---|
| `name` | `manifest.mcp.tool_name` | Replace `.` in `id` with `_` (`control_lti_bode`). Use only `[a-zA-Z0-9_-]` |
| `title` | `manifest.title` | |
| `description` | `description` + accuracy grade + tolerance class + determinism | Write for the model |
| `inputSchema` | `manifest.input_schema` (inline all `$ref` references) | MUST fully expand `$ref` because some clients cannot resolve external references |
| `outputSchema` | Envelope schema with `result` replaced by `oneOf [null, output_schema]` | MUST allow null because error envelopes have a null `result` |
| `annotations` | `readOnlyHint: true`, `idempotentHint: true`, `openWorldHint: false` | Pure computational operators |
| `_meta` | `aeoi/id`, `aeoi/version`, `aeoi/grade`, `aeoi/spec`, `aeoi/manifest` | Preserve the original id |

- C-1 Operator errors (`E.*`, including schema validation failures) MUST return as ordinary tool results with `isError: true` and the error envelope in `structuredContent`. Servers MUST NOT use JSON-RPC protocol errors for them because this hides remediation from the agent. Reserve JSON-RPC errors for protocol issues (unknown tool `-32602`, unknown method `-32601`, parse failure `-32700`, missing resource `-32002`).
- C-2 The server SHOULD expose resources for `aeoi://operators` (catalog), `aeoi://operators/{id}/{version}/manifest`, `…/credentials` and `aeoi://schemas/{name}/{ver}`. The reference implementation provides the catalog, manifests and schemas. The credentials resource remains pending.
- C-3 Large outputs SHOULD use `exec.output_encoding = "b64"` (L-5). If the output exceeds `limits`, return `E.RESOURCE.OUTPUT_TOO_LARGE` and suggest sampling or returning only metrics. This edition leaves resource-link output unspecified.
- C-4 For large tool catalogs, the server SHOULD support namespace filters (reference implementation example `aeoi-mcp --namespace control.lti`).
- C-5 For `protocolVersion` negotiation during `initialize`, the reference implementation supports `2025-06-18`, `2025-03-26` and `2024-11-05`, falling back to `2025-06-18` if the client requests another version.
- C-6 The server SHOULD provide the read-only tool `aeoi_verify` (4.3 R-5/R-6) with arguments `{operator, arguments, envelope}`. It returns a verdict object in `structuredContent` with `isError: true` on failure. This verification tool has no operator manifest. Identify it in `tools/list` with `_meta["aeoi/kind"] = "verifier"`.

<a id="sec-8-2"></a>

### 8.2 Core Rust trait

See [Reference implementation §8.2](docs/reference-impl.md).

<a id="sec-8-3"></a>

### 8.3 Bindings

- B-1 All bindings MUST return the same envelope structure. A binding MUST NOT rewrite numerical values or error codes on its own.
- B-2 Python bindings MUST release the GIL for long computations.

For the status of each binding, see [Reference implementation §8.3](docs/reference-impl.md).

<a id="sec-8-4"></a>

### 8.4 LLM function-calling bindings

When exposing operators to LLM function-calling interfaces, bindings generate function declarations, check provenance and manage turns according to the following rules. See §8.4 of `docs/reference-impl.md` for the `aeoi-web` reference implementation (test bench, evaluation and results).

**Function declarations.** Set `name` = `manifest.mcp.tool_name` and `description` = `[id] description` + preconditions + exclusions (+ “SISO only” when applicable). Generate `parameters` from the input schema in two steps.

1. Narrow and simplify for all providers (F-6). Keep only the `DenseMatrix` branch of `Matrix`, fix `dtype: "f64"` and require a two-dimensional `shape`. Remove `exec`, `time_unit`, `state_names`/`input_names`/`output_names` and `structure`. Incorporate `x-aeoi-shape-constraints` into the description (F-2). OpenAI-compatible providers use the JSON Schema from this step directly.
2. Convert to the provider's supported schema subset. The following table illustrates the Gemini OpenAPI subset. Lossy mappings MUST only reduce the constraints visible to the model. The operator still validates the full input schema.

| JSON Schema | Gemini `parameters` | Lossy? |
|---|---|---|
| `type`, `description`, `properties`, `required`, `items`, `minItems`/`maxItems`, `minimum`/`maximum`, `minLength`/`maxLength`, `pattern` | Unchanged | No |
| String `enum` / string `const` | `type: string` + `enum` (`const` becomes a single-value enum) | No |
| Non-string `const`/`enum` | Include in description (“must equal …”) | Yes |
| `type: [T, "null"]` | `type: T` + `nullable: true` | No |
| `oneOf` | `anyOf` (single-value discriminator enums still distinguish branches) | Yes (mutual exclusion) |
| `prefixItems` (complex `[re, im]`) | Homogeneous `items` + `minItems = maxItems = 2` | Yes (positional types) |
| `exclusiveMinimum`/`exclusiveMaximum` | `minimum`/`maximum` + description “must be > x” | Yes (boundary value itself) |
| `default` | Include in description (“default …”) | Yes |
| `additionalProperties: false` | Omit | Yes (operator schema enforces it) |
| Free-form map with only `additionalProperties` | Narrow to an `object` without fixed properties and list key names in the description | Yes |
| Scalar union of numbers, complex values, booleans and non-finite values | Narrow to `number` | Yes |
| Other keywords (`$schema`, `title`, extensions) | Discard | Yes |

In a function-calling projection, every name in `required` MUST appear in `properties` at the same level. This applies to the **projected tool declaration**. Branches in the original JSON Schema may refer to outer fields. For example, the [BMD input](examples/stats.doseresponse.bmd/input.schema.json) uses a composite constraint for two data sources. The binding tells the model to choose one, and the operator validates against the original schema. Sending branches containing only `required` directly to Gemini can cause rejection of the entire tool list before any invocation.

**Turn budget (AL = agent loop).** Models often exhaust their turns without submitting even after obtaining results (4 of 7 tasks in the v0.3.6 live model run).
- AL-1 A loop with a turn limit and a designated tool as the only submission channel (`submit_design` in design evaluation) MUST state the limit in the system prompt (“At most N model turns. The final turn is for submission only.”).
- AL-2 With 2 turns remaining including the current one, the binding MUST inject a notice prefixed with “（系统提示）” (“system notice”) asking for submission now or next turn. On the final turn it MUST offer only the submission tool and inject another notice saying “This is the final turn. Submit only, and state which metrics you have not confirmed using tools.” These notices do not count as user text and are excluded from provenance checks under F-5(c). Omit the first notice when `max_steps < 3`.
- AL-3 The binding MUST NOT submit on the model's behalf (e.g. by treating the last call's arguments as the answer). The model must write its own submission. The report MUST record the number of injected notices (`budget_notices`). A missing submission is recorded as unsubmitted and scores 0.

**Provenance checks (F-5(c)).** For parameters marked `x-aeoi-provenance: "user"` (only `c2d.ts` in v0.3.1), add a required `_user_quote` argument to the function declaration. End the tool description with “The user must supply ts. Never assume it. If missing, ask the user first and do not call this tool.” Before invoking the operator, check that the quote occurs in the user's own messages (excluding injected notices starting with “（系统提示）”) after stripping whitespace and LaTeX symbols such as `$` and `{}` from both. The quote must contain a number equal to the parameter. Numerical matching MUST accept SI prefix conversions (`3.5kHz` matches 3500) and convert Hz ↔ rad/s using 2π when the quote includes an explicit unit and the parameter declares one (`x-aeoi-unit` or suffix `_hz` / `_rad_s`). For example, `85 Hz` matches `wc_rad_s = 534.07`. Never apply this conversion to unitless quotes. Accept relative error of 10^{-6}, or agreement after rounding the converted result to at most 8 decimal places with relative error no greater than 10^{-4} (F-5(c)). Never justify 0.1458 by citing a number on a different scale such as “0” at the lower bandwidth edge. Array arguments MAY cite each element separately. On failure return `E.VALIDATION.UNGROUNDED_INPUT` with `details.field/value/quote` and, when the source span cannot be uniquely identified, `details.candidate_spans`. If the user's text contains a unique matching span, remediation MUST provide a `modify_input` patch rewriting `_user_quote` to that span (`replace_quote_with_source_span`) together with `ask_user`. Otherwise offer only `ask_user`. Do not invoke the operator. Direct web calls (`/api/call`) and reevaluation of old reports with `rescore` skip this check and simply remove `_user_quote`.

<a id="sec-8-5"></a>

### 8.5 Browser binding

The browser calls the same operators via WebAssembly. See [Reference implementation §8.5](docs/reference-impl.md). The [online test bench](https://yuanqingfei.me/aeoi/) supports `?lang=zh` and `?lang=en`. Switching languages changes the prompts and interface text while preserving operator IDs, error codes and the original envelopes. See the [test bench guide](docs/testbench.md).

For provenance checks the reference binding excludes injected messages beginning with `（系统提示）` or `(system note)`. The model cannot use these messages as evidence that a user supplied a parameter.

<a id="sec-8-6"></a>

### 8.6 Capability negotiation

- NG-1 **Location**. The client declares the features it understands in `params.capabilities.experimental.aeoi` of `initialize`, and the server declares the features it supports in `capabilities.experimental.aeoi` of the result. MCP reserves no top-level key for third-party capabilities, so `experimental` is the agreed extension point.
- NG-2 **Declaration object**. Both sides use one structure and every field is optional: `spec` is an array of wire protocol identifiers understood, in descending order of preference; `request` is an array of optional request-side feature IDs (`method_policy`, `output_encoding_b64`, `sparse`, `units`, `target_relative_error`); `envelope` is an array of optional envelope section IDs (`method_selection`, `composition`, `units`, `guards`, `accuracy_assessment`); `verifier` is a boolean stating that `aeoi_verify` (C-6) is offered or used. Unknown IDs MUST be ignored rather than rejected, so that new features can be rolled out gradually.
- NG-3 **Server reply**. The server MUST answer with `capabilities.experimental.aeoi` holding its own complete declaration plus `negotiated`: `spec` is the first identifier in the client order that the server also supports; `request` and `envelope` are intersections ordered as declared; `verifier` is the logical and of both sides. `negotiated` states only the features both sides accept for this session.
- NG-4 **Default**. When the client sends no `experimental.aeoi`, the server MUST keep the baseline behavior, byte for byte as before this section, and set `negotiated` to the baseline set. It MUST NOT reject any request because the client declared nothing.
- NG-5 **Negotiation does not change numbers**. `negotiated` MUST NOT affect the computed result of any operator: one request has the same `output_hash` under every negotiated set. It decides only which optional request fields a client may send and which encoding a server may use on its own; encoding is already outside `output_hash` (3.7).
- NG-6 **The server stays inside the set**. The server MUST NOT use a feature outside `negotiated` on its own initiative; with no `output_encoding_b64` declared by the client it MUST NOT return `DenseMatrixB64` by itself. An explicit request in `exec` is exempt, because that is the request itself and follows L-5.
- NG-7 **Request features that were not negotiated**. A client may still send such fields and the server MUST handle them under the existing rules, with error codes unchanged by negotiation: an implementation without `method_policy` still returns `E.VALIDATION.SCHEMA` under MS-8. Negotiation informs the client in advance; it does not change how a call fails.
- NG-8 **No overlap in `spec`**. The server MUST NOT fail `initialize` for this reason. It answers with its declaration as usual and sets `negotiated.spec` to null, leaving the decision to the client. Refusing the connection would deny the client even the diagnostic information.
- NG-9 **Resource mirror**. The server SHOULD offer the read-only resource `aeoi://capabilities` holding the server declaration without `negotiated`, which belongs to a session. Catalog tools that open no session discover the supported features there.

The [third-party SDK](sdk/python/README.md) implements this section and serves as a starting point for a new implementation.

<a id="sec-9"></a>

## 9. Governance

| Subject | Basis | Outcome |
|---|---|---|
| One invocation | §4.1 E-11 through E-13 | Trust claim, scope of spot checks and unreliable fields |
| Comparison of an operator version against references | §7.3, §7.4 | Accuracy grade and credentials |
| Implementation compliance | §9.1 | L1, L2 or L3 |
| Cross-implementation behavior for a specified version and method | §9.4 CF-11 | Pass, pass with deviation, fail or skip |

<a id="sec-9-1"></a>

### 9.1 Compliance levels

| Level | Requirements | Purpose |
|---|---|---|
| L1 Basic | Manifest, strict input/output schemas, envelope and structured errors including remediation | Experimental integration |
| L2 Trusted | L1 + complete trust metadata + reproducibility (all Chapter 6 MUST requirements) + replay tests | Minimum for production registries |
| L3 Verified | L2 + verification credentials at grade A or B + CI signature + continuous parity tests | Platform “verified” badge |

L3 is an implementation compliance level. A `verified` claim in a single receipt does not imply L3 compliance. For measured coverage by implementation, see the [conformance report guide](conformance/README.md).

<a id="sec-9-2"></a>

### 9.2 Versioning and deprecation

- G-1 Breaking changes (MAJOR) include deleting or renaming input/output fields, changing defaults in ways that affect results, changing units, tightening schemas, changing error code meanings and widening a tolerance class.
- G-2 MINOR changes include new optional inputs, new output fields, additional error codes or warnings and improved accuracy.
- G-3 PATCH changes include bug fixes within the original tolerance class and performance improvements. If a fix moves results outside the original tolerance, treat it as MINOR and explain it in the changelog.
- G-4 Under SemVer, MINOR releases in the 0.x series may introduce breaking changes (as in v0.1 → v0.2, see Chapter 13).
- G-5 For deprecation set `deprecated {since, replaced_by, removal_after}` in the manifest. Calls MUST return `W.LIFECYCLE.DEPRECATED`. The deprecation period is ≥ 2 MINOR versions or 90 days, whichever is longer.
- G-6 The registry MUST allow multiple MAJOR versions of the same `id` to coexist. The MCP tool defaults to the latest stable MAJOR.
- G-7 **Version of the wire protocol identifier** (added in v0.7.0): `spec` (`aeoi/<MAJOR>.<MINOR>`) and the version inside each core schema `$id` are one number, and it MUST rise only for an **incompatible** change to the message structure: removing or renaming an envelope field, tightening a common schema, changing what an existing field means, or anything else that stops a caller who knows only the old identifier from reading a response correctly. Adding an optional request field, an optional envelope section, an error code or a warning code MUST NOT raise it: [8.6 capability negotiation](#sec-8-6) tells the caller about those, the version does not. The draft number in the document title and the operator versions (G-1 ... G-3) run on their own and MUST NOT move the wire identifier. When it does rise, the value of `spec`, the `$id`s, the generated file name and the golden directories change together, and the changelog states where the incompatibility lies.

<a id="sec-9-3"></a>

### 9.3 Checklist for adding an operator

1. Choose an `id` and write down the mathematical definition and preconditions.
2. List public references (including DOIs), declare clean-room provenance and verify backend licensing.
3. Write the manifest (including `sparse_support`, `encodings` and `limits`) and input/output schemas (`additionalProperties:false`, units and ranges).
4. List all error codes and warnings. Provide at least one remedy per error code. Use scale-invariant numerical criteria (X-4a).
5. Implement `validate()`, `execute()` and `estimate()`.
6. Implement trust fields (residuals, condition numbers, error estimates and their basis). The `checks` values are normally booleans. See §4.1 E-11 for when null is allowed.
7. Write the parity spec with case families (matrix or state-space inputs MUST include `memory_order_nonsymmetric`, see §0), tolerance class, comparison mode and expected error/warning cases.
8. Generate development data in `golden/<engine>/…` using open-source references. Register the reference version and golden_store (§7.1 V-3a). For MATLAB comparisons, follow §7.1 V-2 on a licensed machine.
9. Run schema validation in CI (Rust and an independent Python validator), plus unit, replay, parity, end-to-end MCP and cross-platform tests.
10. Conduct numerical and interface reviews, including whether error messages and remediation are actionable.
11. Write the operator contract in `profiles/10.NN-<op>.md` (semantics, normative clauses, links to examples and parity specs). Add a row to the Chapter 10 index and document any new general rules in the relevant sections of this specification.
12. Add an entry to `CHANGELOG.md` covering motivation, specification changes, implementation work, issues found and results.
13. Generate credentials, assign the accuracy grade and compliance level, and publish.

<a id="sec-9-4"></a>

### 9.4 Cross-implementation conformance

**Reading a report.** Check the suite fingerprint, implementation version and method first. Then review failures, known deviations and reasons for skips. A skipped case has not passed its acceptance check. See the [suite documentation](conformance/README.md) for runner capabilities, case migration and coverage, the [verification report](reports/verification.md) for checks and gaps by requirement, and the [binding suite](conformance/binding/README.md) for CF-12.

The compliance levels in 9.1 assess an operator implementation's own quality (schemas, envelopes, reproducibility and credentials). This section asks **whether a different implementation behaves equivalently to the reference implementation**. The two assessments are independent. An L2 implementation can fail this suite and vice versa. This section defines the decision rules and suite contents. Suite v0.2 (`conformance/`, containing the runner, independent hash recomputation and a second implementation in Python covering only `lyap`) had numerical rules for 6 operators (`lyap`, `poles_zeros`, `bode`, `step`, `lqr`, `c2d`). The reference implementation passed all of them (`conformance/README.md`).

- CF-1 **Subjects and integration forms.** Conformance applies to operator implementations (CF-1 – CF-11) and bindings exposing operators to models (CF-12). Operator implementations have two integration forms, independent of levels L1 – L3 in 9.1.
  - **Wire level (wire).** A standalone executable exposes operators over MCP stdio (8.1, C-1). The runner interacts only with that executable. Any language can implement this form.
  - **Kernel level (kernel).** An implementation supplies only a numerical kernel plugged into a host such as `aeoi-core`. The host handles validation, receipts and fingerprints. The kernel interface remains undefined (12.1 item 17). The `aeoi-capi` of 8.3 serves a different purpose. It is a C ABI for calling AEOI that wraps an entire operator with JSON input and output, with no interface for plugging kernels into a host.

  Declare conformance separately per (operator id, version, method id) tuple (CF-11). Implementations may not claim AEOI compliance for undeclared operators.
- CF-2 **Reuse golden data and `parity.yaml` without introducing a separate case format.** Each case is a `golden/<engine>/<op>/<ver>/<name>.json` file (`request`, `expected`, `reference_env`, `case_family`). The operator's `parity.yaml` specifies tolerance classes, `compare` rules, expected errors and expected warnings by family (V-4 – V-10). The suite combines these two sources with the method cases of CF-10. Operators with matrix inputs MUST include the `memory_order_nonsymmetric` family (Chapter 0). The runner asserts that flattening a request in column-major order causes deviation beyond tolerance. The maximum “deviation / tolerance” over all numerical checks for that operator must exceed 1e3, or the request must be rejected. Checking one field alone can miss the mistake. Since eig(Aᵀ) = eig(A), poles remain fixed while zeros and DC gain can change. This is an inexpensive and particularly effective test of a second implementation.
  - **Identity.** All case_id values in one run MUST be unique. Original IDs include storage engine, operator, reference version, case family and full canonical content digest. Derived IDs MUST bind the parent ID, transformation type and parameters. Duplicate IDs, unselected known deviations and legacy short IDs MUST trigger errors.
  - **Default-value cases.** The runner derives these from successful golden cases without storing them. For each top-level field with a `default` in the suite's input schema (`examples/<op>/input.schema.json`, independent of the tested manifest), derive an omission variant when the case explicitly supplies the default and an explicit-default variant when it omits the field (at most 3 per operator, field and direction). Both ask the same question (F-7, H-1). The result MUST be bitwise identical to the original request's result (equal `output_hash`, including echoed `convention` fields), and both `input_hash` and `fingerprint.request` MUST match. Record a skip if the explicit field does not apply in the requested mode and the implementation returns `E.VALIDATION.OPTION_CONFLICT` per F-8 with that field in `conflicting_fields`. The runner does not yet derive cases for nested defaults (e.g. inside `time`).
- CF-3 **Communication and execution.** The runner drives the implementation under test exclusively through MCP stdio (`initialize`, `tools/list`, `tools/call`, `resources/read`). It reads the manifest from `aeoi://operators/{id}/{version}/manifest` (M-1). Legacy programs without MCP need a thin MCP stdio adapter to pass the wire suite. Invoke the runner (see `conformance/README.md`) with `python3 conformance/aeoi_conformance.py run --impl "<launch command>" --operators all|<id,…> --report report.json`. For operators declaring `bitwise`, `platform_bitwise` or `seeded` (M-7), the runner executes every request twice. The two `output_hash` values MUST match (P-7).

#### Envelopes and numerical comparisons

- CF-4 **Fields that must match.**
  - The envelope's `operator.id` and `operator.version` MUST match the manifest under test. Comparing implementations of the same contract requires identical operator IDs and versions.
  - Whether `status` is `error` must match the case expectation. Expected errors require matching `error.code` values. Warning codes listed in `expect_warning` MUST appear (§7.1 V-7).
  - For successful calls with receipts, implementations MUST produce identical `fingerprint.request` values for the same operator, version and canonical input. See §4.3 R-3 for the formula and §3.7 H-1 for encoding independence. Request fingerprints across operator versions cannot be compared directly.
- CF-5 **Fields that may differ.**
  - The distinction between `ok` and `ok_with_warnings`. Threshold-based warnings can change across implementations or platforms (8.5). Check only the warnings specified by CF-4. E-2 ensures that `status` depends only on whether warnings are present, so no separate check is needed.
  - `fingerprint.result` and `output_hash`. Kernels may differ in final rounding (4.3 R-3). P-7 requires repeatability on the same implementation and platform for the same request.
  - The method id may differ from the reference implementation's method id (MS-1, MS-2).
  - `timing`, `build`, `platform`, `cpu_features`.
- CF-6 **Numerical comparisons.**
  - Follow `compare` in `parity.yaml`. Compare each top-level output field using a relative norm (`rel_fro`, reducing to relative error for scalars and using the 2-norm for vectors). Strings, booleans, keys and array lengths must match exactly. **Compare polynomial coefficients by norm as well. Avoid elementwise comparison.**
  - Use field-specific rules in `parity.yaml` when present (e.g. absolute differences in dB and degrees with phase modulo 360 for `bode`, and maximum difference relative to max|y_ref| for y in `step`). The preceding `rel_fro` rule is the default. The runner MUST document its actual formulas under `conformance_compare` in `parity.yaml` so that others can reproduce the suite without reading runner code.
  - Match unordered quantities (poles, zeros, eigenvalues) as sets per V-5 and 3.10 R-2. Compare invariants for state-space realizations, eigenvectors and Schur bases (V-5). Use V-5a for K in multi-input `place` and I-10 for time metrics in `stepinfo`.
  - The suite fixes the tolerance class and κ scaling in `parity.yaml` (7.2, V-6). The manifest's `tolerance_class` is a self-declaration and MUST NOT determine acceptance tolerances, since a wider declaration could otherwise secure a pass. **The runner computes κ from the reference request or reference values, excluding all self-reported quantities** (`trust.error_estimate`, `trust.condition`, `trust.derived`). Self-reported error scaling in §7.1 V-6 applies only to the reference implementation's own parity tests. For every implementation, including the reference, the cross-implementation suite MUST NOT relax tolerances based on the tested implementation's `error_estimate`.
  - High-precision references (e.g. mpmath) use the same κ-scaled tolerances as other engines. They improve reference values without raising the requirements. Stricter targets in `parity.yaml` for the reference implementation itself (e.g. “1e-12 without relaxation”) do not set the conformance threshold. `conformance_compare` specifies the actual conformance tolerance.
  - State-space realization invariants (v0.4.2, using `c2d` as an example). The runner compares transfer function values at points it chooses (several points on the unit circle away from reference poles for discrete systems), then compares the pole sets and D. It omits direct comparisons of A, B and C because similarity transformations yield equally valid realizations. For transfer function outputs, divide numerator and denominator by the leading denominator coefficient before comparing coefficients, since both are determined only up to a common factor.
  - The `verify` replay comparison in 4.3 R-5 uses ‖·‖∞ while `parity.yaml` uses `rel_fro`. Both norms coexist. The conformance suite uses the latter (12.1 item 14).
- CF-7 **Acceptance tolerances and self-reported error bounds.** Suite-defined acceptance tolerances (CF-6) set the minimum compliance standard. If the tested implementation's receipt has `exactness.bound_kind` of `rigorous` or `a_priori` and a numeric `bound`, that `bound` MUST be no greater than the case's acceptance tolerance. Otherwise the claim itself violates the contract. For `a_posteriori_heuristic` and `none`, record the values for information and decide solely by actual deviation. An exception (v0.4.21, PY-64) applies to elementwise enclosures such as RT-4 inclusion radii. Here `bound` is a radius rather than global error. Instead of comparing it to the acceptance tolerance, check the claim itself. Each true value MUST lie in its declared region (claim check). This is stronger than a bound-versus-tolerance check and covers clustered roots whose radii naturally far exceed tolerance. Justified larger deviations for individual cases MUST appear in declared `known_deviations` (case, actual deviation and reason). Count these as “pass with deviation” separately from full passes. A typical example is an ill-conditioned problem where the forward error of a backward-stable algorithm without refinement exceeds the κ-scaled tolerance, but the backward error independently checked by the runner (e.g. CARE residual for `lqr`) passes (12.1 item 23). The runner reads these via `--known-deviations`. Only numerical deviations qualify. Structural failures (shape, error code or fingerprint) do not.

#### Contracts, remediation and method selection

- CF-8 **Mechanical checks of receipts and manifests.** The runner independently checks declarations.
  - Each manifest must validate against `schemas/manifest.schema.json` (failure causes all cases of that operator to fail) and set `provenance.clean_room.declared` to true (Chapter 0). Responses must validate against the envelope schema and the operator's output schema (`pass_rule` in `parity.yaml`).
  - Every `E.*` and `W.*` code in a response MUST be declared in that manifest (E-7, 5.1, with framework codes covered by E-7a).
  - The runner rederives `receipt.evidence.claim` under E-11 and E-12 from the manifest's `receipt.postconditions`, `coverage`, `na_allowed` and the response's `trust.checks`. It MUST match the response. A false postcondition precludes a `verified` claim.
  - A JSON `null` in `trust.checks` is valid only for names in `receipt.na_allowed`. The runner treats unauthorized `null` values and missing fields as unsatisfied and rederives the claim as above. Authorized `null` values do not count as failures.
  - The receipt's `method.id` MUST belong to the set of methods allowed by the manifest (MS-1).
  - (Recommended) For `lyap`, `lqr`, `place`, `poles_zeros` and similar operators, the runner independently checks postconditions (residuals, closed-loop pole locations) using a different code path from the implementation under test, following the independent E-12 and E-13 checks in `scripts/validate_examples.py`. Since v0.4.2 this applies to `lqr`. From returned S and K the runner recomputes the CARE residual, consistency of K with S, symmetry of S and stability of A − BK. It normalizes the residual by term magnitudes (backward error form) without inverting R, since at cond(R) of 1e12 the runner's own rounding could otherwise cause a false verdict.
- CF-9 **Errors, boundaries and remediation.** In addition to ordinary paths the suite MUST include at least one trigger for each error code declared in the manifest (`expect` in `parity.yaml`), protective rejections (e.g. the relative-degree limit of `series`, I-7) and errors with `modify_input` remediation. The runner patches the request and calls again. The result MUST pass validation (X-9). After applying a patch relaxing a declared tolerance, if the operator declares `refinement_consistent`, this field MUST be true. Otherwise the case fails because the implementation should not have offered the patch (X-9, IN-5).
  - **Runner scope.** Apply each patch independently to the original test input using the add, remove and replace subset of the error schema. Record a new domain or numerical error after successful validation as `validated_only`, retaining the code without claiming computational success. Persistence of the original error, a validation or resource error, or an invalid patch all cause failure. Tolerance relaxation still requires the stricter success condition above. Replay only suite test inputs. Changes within user sessions follow §5.2 X-6.
- CF-10 **Method cases.** For every registered method in the manifest (MS-1), the runner MUST run all cases for the operator with `exec.method_policy = {"require": ["<method id>"]}`, counting results separately per method (MS-3). An implementation with an untested declared method cannot pass. Additional selection cases check that omission selects `default`, that `require` with a registered method succeeds with matching `method_selection.used`, and that `require` with an unregistered id or unsatisfiable `constraints` returns `E.VALIDATION.METHOD_UNAVAILABLE` with available methods in `details`. Sending `method_policy` to an implementation lacking support yields `E.VALIDATION.SCHEMA` (MS-8). Single-method operators need only three checks (default, `require` with an unregistered id and `require` with the sole method). Derive method cases from original cases as needed, keeping the golden structure, recording the parent ID and adding `method_policy` to `request.exec`. **Results from every method MUST fall within the same acceptance tolerance.** This checks that changing methods preserves results.

#### Reports and bindings

- CF-11 **Declarations and reports.** The runner produces a report and the implementation publishes a machine-readable declaration. Include at least the implementation name, version and form (wire or kernel), suite version and `suite_hash`, results by (operator, version, method id) tuple (`pass`, `pass_with_deviation`, `fail`, `skip`), `known_deviations`, counts of passing cases by `reference_env.engine` and whether that engine shares the tested method's `backend` (M-6). Determine shared origin mechanically. Extract library routine names from `reference_env.engine` (dotted names such as `numpy.fft` and `scipy.integrate`, expand `python-control` into `python-control`, `scipy.linalg` and `slycot`, and include `mpmath` and `matlab`). If any appears as a whole word in the tested method's `backend.library` or `backend.routine`, classify it as shared. Implementations therefore MUST accurately list the numerical core's library routines in `backend`. Include the kernels, numerical libraries and versions used. Shared-origin references demonstrate suite portability alone and cannot establish interchangeability. Declarations MUST list shared-origin passes separately from independent passes (mpmath, analytical solutions, V-1 ②).

  Example report fields (per-case details omitted, see CF-11a and the [runner guide](conformance/README.md) for all fields).

  ```json
  { "suite_version": "…", "suite_hash": "sha256:…",
    "impl": { "serverInfo": { "name": "…", "version": "…" }, "form": "wire" },
    "results": [ { "operator": "control.math.lyap", "version": "0.4.0", "method": "<method id>",
                   "pass": 0, "pass_with_deviation": 0, "fail": 0, "skip": 0,
                   "by_engine": { "python-control": { "n": 0, "same_backend": true },
                                  "mpmath": { "n": 0, "same_backend": false } } } ],
    "known_deviations": [] }
  ```
- CF-11a **Suite fingerprint.** suite_hash MUST bind the suite version, selected reference data and relative paths, comparison rules and tolerances, derivation logic, compatibility list, common schemas and the selected operators' manifests and input/output schemas. Reports list dataset_hash, rules_hash, schema_hash and a separate deviations_hash. Each case records its reference version, suite contract version and actual version under test (null if absent). Derived cases record parent_id. The storage directory alone cannot establish the reference method or precision.
- CF-12 **Binding conformance.** A separate suite assesses the binding independently of the operator implementation. It checks function declarations generated from manifests and input schemas with visible lossy mappings (8.4), provenance checks and `UNGROUNDED_INPUT` under F-5(c), echoed `convention` fields under F-7, F-8 and K-6 (no subsampling of systems), AL-1 – AL-3 and policy merging under MS-10 and MS-11.

The [CF-12/1 binding suite](conformance/binding/README.md) observes a real binding through a JSON Lines adapter. Offline runs use fixed inputs to check declarations for two providers, group selection and incremental loading, quotes and patch replay, echoed defaults, result views, method policy and turn budgets. Each group also runs a negative control. The report records suite and adapter fingerprints and per-group results. Any failed group or undetected negative control fails the entire run.

When the entire `_user_quote` object is missing, the repair patch creates it with `add`. When the parent exists but the field is missing, add the field within the object. Use `replace` only for an existing target field. Handle an empty intersection of method policies under MS-6 so that the internal empty set is never mistaken for an invalid array supplied by the caller. A single allowed turn is also the final turn.

Scripted rehearsals and end-to-end evaluations with real models are labeled `rehearsal` and `live`, respectively. Live evaluations record provider, model, question fingerprint, completion status and individual results. Quota interruptions and service errors count as incomplete. Publish both separately from offline conformance and exclude them from operator pass rates.

<a id="sec-10"></a>

## 10. Operator contracts

Each profile MUST begin with the version and tolerance class of every operator it defines. The version contributes to the request fingerprint (§4.3 R-3). A profile can cover several operators, as in §10.13. Section numbers remain stable across domains. Follow the section link for the contract or an operator name for examples.

`bode` and `step` share the plant below. `lqr` uses the classic double integrator. Examples added in v0.3 (§§10.4–10.12) reuse the plant where possible and include values that can be checked by hand.

Plant G(s) = 4 / (s² + 1.2s + 4) with ωn = 2 rad/s, ζ = 0.3 and poles −0.6 ± 1.9079j.

[Control systems](#domain-control) · [Linear algebra](#domain-linalg) · [Signal processing](#domain-signal) · [Interpolation, fitting and polynomials](#domain-interp) · [Calculus and differential equations](#domain-calculus) · [Nonlinear equations and optimization](#domain-nonlinear) · [Statistics and dose–response](#domain-stats)

<a id="domain-control"></a>

### Control systems

| Contract | Operators and examples | Description |
|---|---|---|
| [10.1](profiles/10.01-bode.md) | [`control.lti.bode`](examples/control.lti.bode/) | Bode frequency response |
| [10.2](profiles/10.02-step.md) | [`control.lti.step`](examples/control.lti.step/) | Step response |
| [10.3](profiles/10.03-lqr.md) | [`control.design.lqr`](examples/control.design.lqr/) | Continuous-time linear quadratic regulator |
| [10.4](profiles/10.04-convert.md) | [`control.lti.convert`](examples/control.lti.convert/) | Conversion between linear time-invariant system representations |
| [10.5](profiles/10.05-poles_zeros.md) | [`control.lti.poles_zeros`](examples/control.lti.poles_zeros/) | Poles, zeros and DC gain |
| [10.6](profiles/10.06-ctrb_obsv.md) | [`control.analysis.ctrb_obsv`](examples/control.analysis.ctrb_obsv/) | Controllability and observability |
| [10.7](profiles/10.07-margin.md) | [`control.analysis.margin`](examples/control.analysis.margin/) | Gain, phase and stability margins |
| [10.8](profiles/10.08-c2d.md) | [`control.lti.c2d`](examples/control.lti.c2d/) | Discretization of continuous-time systems |
| [10.9](profiles/10.09-impulse.md) | [`control.lti.impulse`](examples/control.lti.impulse/) | Impulse response |
| [10.10](profiles/10.10-lyap.md) | [`control.math.lyap`](examples/control.math.lyap/) | Lyapunov equation |
| [10.11](profiles/10.11-place.md) | [`control.design.place`](examples/control.design.place/) | Pole placement |
| [10.12](profiles/10.12-dlqr.md) | [`control.design.dlqr`](examples/control.design.dlqr/) | Discrete-time linear quadratic regulator |
| [10.13](profiles/10.13-composition-pid-stepinfo-pade.md) | [`control.lti.series`](examples/control.lti.series/)、[`control.lti.parallel`](examples/control.lti.parallel/)、[`control.lti.feedback`](examples/control.lti.feedback/)、[`control.design.pid`](examples/control.design.pid/)、[`control.lti.stepinfo`](examples/control.lti.stepinfo/)、[`control.lti.pade`](examples/control.lti.pade/) | Series, parallel and feedback connections, PID, step metrics and Padé approximation |
| [10.14](profiles/10.14-loopsens.md) | [`control.analysis.loopsens`](examples/control.analysis.loopsens/) | Loop sensitivity and named roles |
| [10.15](profiles/10.15-lsim.md) | [`control.lti.lsim`](examples/control.lti.lsim/) | Response to arbitrary inputs |
| [10.16](profiles/10.16-pidtune.md) | [`control.design.pidtune`](examples/control.design.pidtune/) | PI/PID tuning by crossover frequency and phase margin |
| [10.47](profiles/10.47-care.md) | [`control.math.care`](examples/control.math.care/) | Continuous algebraic Riccati equation (possibly indefinite Q, stabilizing solution and residual postconditions) |
| [10.48](profiles/10.48-dare.md) | [`control.math.dare`](examples/control.math.dare/) | Discrete algebraic Riccati equation |
| [10.49](profiles/10.49-kalman.md) | [`control.design.kalman`](examples/control.design.kalman/) | Steady-state Kalman estimator (continuous and discrete, prediction and filtering gains) |
| [10.54](profiles/10.54-nyquist.md) | [`control.lti.nyquist`](examples/control.lti.nyquist/) | Nyquist plot and stability criterion |
| [10.55](profiles/10.55-dcgain.md) | [`control.lti.dcgain`](examples/control.lti.dcgain/) | Steady-state gain (DC gain) |
| [10.90](profiles/10.90-balreal.md) | [`control.lti.balreal`](examples/control.lti.balreal/) | Balanced state-space realization |
| [10.91](profiles/10.91-minreal.md) | [`control.lti.minreal`](examples/control.lti.minreal/) | Minimal realization and pole-zero cancellation |
| [10.92](profiles/10.92-d2c.md) | [`control.lti.d2c`](examples/control.lti.d2c/) | Discrete-to-continuous conversion |
| [10.93](profiles/10.93-rlocus.md) | [`control.analysis.rlocus`](examples/control.analysis.rlocus/) | SISO root locus |
| [10.96](profiles/10.96-nichols.md) | [`control.lti.nichols`](examples/control.lti.nichols/) | SISO Nichols chart data |

<a id="domain-linalg"></a>

### Linear algebra

| Contract | Operators and examples | Description |
|---|---|---|
| [10.19](profiles/10.19-linsolve.md) | [`linalg.system.solve`](examples/linalg.system.solve/) | Linear systems of equations (optional accuracy target and exact verification) |
| [10.22](profiles/10.22-eig.md) | [`linalg.decomp.eig`](examples/linalg.decomp.eig/) | Eigenvalues and eigenvectors (optional spectral value accuracy target) |
| [10.23](profiles/10.23-svd.md) | [`linalg.decomp.svd`](examples/linalg.decomp.svd/) | Singular value decomposition (optional spectral value accuracy target) |
| [10.35](profiles/10.35-inv.md) | [`linalg.matrix.inv`](examples/linalg.matrix.inv/) | Matrix inverse (columnwise refinement, condition number, reliability flag, optional accuracy target and exact verification) |
| [10.36](profiles/10.36-det.md) | [`linalg.matrix.det`](examples/linalg.matrix.det/) | Determinant (overflow-safe log magnitude and sign, error estimate and distinguishability from zero) |
| [10.37](profiles/10.37-rank.md) | [`linalg.subspace.rank`](examples/linalg.subspace.rank/) | Numerical rank (threshold and ambiguity) |
| [10.38](profiles/10.38-basis.md) | [`linalg.subspace.basis`](examples/linalg.subspace.basis/) | Orthonormal bases for the range and null space (orth and null) |
| [10.39](profiles/10.39-pinv.md) | [`linalg.matrix.pinv`](examples/linalg.matrix.pinv/) | Moore–Penrose pseudoinverse |
| [10.40](profiles/10.40-norm.md) | [`linalg.matrix.norm`](examples/linalg.matrix.norm/) | Vector and matrix norms |
| [10.41](profiles/10.41-cond.md) | [`linalg.matrix.cond`](examples/linalg.matrix.cond/) | Condition number |
| [10.42](profiles/10.42-lu.md) | [`linalg.decomp.lu`](examples/linalg.decomp.lu/) | LU factorization with a 0-based permutation vector |
| [10.43](profiles/10.43-qr.md) | [`linalg.decomp.qr`](examples/linalg.decomp.qr/) | QR factorization (economy size by default, R_ii ≥ 0) |
| [10.44](profiles/10.44-chol.md) | [`linalg.decomp.chol`](examples/linalg.decomp.chol/) | Cholesky factorization with a symmetry check and identification of the failing column |
| [10.56](profiles/10.56-expm.md) | [`linalg.func.expm`](examples/linalg.func.expm/) | Matrix exponential (Higham scaling and squaring with Padé-13, commutator residual and overflow detection) |
| [10.57](profiles/10.57-schur.md) | [`linalg.decomp.schur`](examples/linalg.decomp.schur/) | Real and complex Schur decompositions (dlanv2-standardized 2×2 blocks and invariant comparisons) |
| [10.58](profiles/10.58-lstsq.md) | [`linalg.system.lstsq`](examples/linalg.system.lstsq/) | Minimum-norm least squares (optional accuracy target and exact verification) |
| [10.83](profiles/10.83-sqrtm.md) | [`linalg.func.sqrtm`](examples/linalg.func.sqrtm/) | Matrix square root |
| [10.84](profiles/10.84-logm.md) | [`linalg.func.logm`](examples/linalg.func.logm/) | Matrix logarithm |
| [10.85](profiles/10.85-geig.md) | [`linalg.decomp.geig`](examples/linalg.decomp.geig/) | Generalized eigenvalues and right eigenvectors |

<a id="domain-signal"></a>

### Signal processing

| Contract | Operators and examples | Description |
|---|---|---|
| [10.17](profiles/10.17-fft.md) | [`signal.spectral.fft`](examples/signal.spectral.fft/) | One- and two-dimensional discrete Fourier transforms (fft, ifft, fft2, ifft2) |
| [10.24](profiles/10.24-butter.md) | [`signal.design.butter`](examples/signal.design.butter/) | Butterworth filter design |
| [10.25](profiles/10.25-filter.md) | [`signal.filter.filter`](examples/signal.filter.filter/) | Digital filtering |
| [10.50](profiles/10.50-filtfilt.md) | [`signal.filter.filtfilt`](examples/signal.filter.filtfilt/) | Zero-phase filtering (MATLAB odd extension and steady-state initialization) |
| [10.51](profiles/10.51-freqz.md) | [`signal.design.freqz`](examples/signal.design.freqz/) | Digital filter frequency response with separate error bounds for numerator and denominator |
| [10.52](profiles/10.52-cheby1.md) | [`signal.design.cheby1`](examples/signal.design.cheby1/) | Chebyshev Type I filter design (passband ripple Rp, cutoff at the passband edge) |
| [10.53](profiles/10.53-cheby2.md) | [`signal.design.cheby2`](examples/signal.design.cheby2/) | Chebyshev Type II filter design (stopband attenuation Rs, cutoff at the stopband edge) |
| [10.64](profiles/10.64-fir1.md) | [`signal.design.fir1`](examples/signal.design.fir1/) | Window-based FIR design (symmetric Hamming window by default) |
| [10.65](profiles/10.65-pwelch.md) | [`signal.spectral.pwelch`](examples/signal.spectral.pwelch/) | Welch power spectral density and periodograms |
| [10.67](profiles/10.67-findpeaks.md) | [`signal.measure.findpeaks`](examples/signal.measure.findpeaks/) | Signal peaks, prominence and width (MATLAB definitions and filter order) |
| [10.68](profiles/10.68-conv.md) | [`signal.filter.conv`](examples/signal.filter.conv/) | Real sequence convolution (direct summation, Dot2, bitwise reproducibility and MATLAB same mode) |
| [10.69](profiles/10.69-xcorr.md) | [`signal.spectral.xcorr`](examples/signal.spectral.xcorr/) | Cross-correlation and autocorrelation |
| [10.70](profiles/10.70-spectrogram.md) | [`signal.spectral.spectrogram`](examples/signal.spectral.spectrogram/) | Short-time Fourier transform and spectrogram (pwelch parameters and defaults, returning s, p, f, t) |
| [10.71](profiles/10.71-hilbert.md) | [`signal.spectral.hilbert`](examples/signal.spectral.hilbert/) | Analytic signal, envelope, instantaneous phase and frequency |
| [10.81](profiles/10.81-resample.md) | [`signal.rate.resample`](examples/signal.rate.resample/) | Rational resampling |
| [10.94](profiles/10.94-decimate.md) | [`signal.rate.decimate`](examples/signal.rate.decimate/) | Integer-factor decimation |
| [10.95](profiles/10.95-ellip.md) | [`signal.design.ellip`](examples/signal.design.ellip/) | Elliptic filter design |

<a id="domain-interp"></a>

### Interpolation, fitting and polynomials

| Contract | Operators and examples | Description |
|---|---|---|
| [10.20](profiles/10.20-interp1.md) | [`interp.grid.interp1`](examples/interp.grid.interp1/) | One-dimensional interpolation including pchip, makima and spline |
| [10.21](profiles/10.21-polyfit.md) | [`fit.poly.polyfit`](examples/fit.poly.polyfit/) | Polynomial fitting |
| [10.33](profiles/10.33-polyval.md) | [`fit.poly.polyval`](examples/fit.poly.polyval/) | Polynomial evaluation (compensated Horner with rigorous pointwise error bounds) |
| [10.34](profiles/10.34-roots.md) | [`fit.poly.roots`](examples/fit.poly.roots/) | Polynomial roots, inclusion radii, clusters and optional per-root accuracy target |
| [10.62](profiles/10.62-lsqcurvefit.md) | [`fit.nonlinear.lsqcurvefit`](examples/fit.nonlinear.lsqcurvefit/) | Nonlinear curve fitting with the lsqnonlin kernel |
| [10.75](profiles/10.75-spline.md) | [`interp.grid.spline`](examples/interp.grid.spline/) | Piecewise cubic interpolation |
| [10.76](profiles/10.76-interp2.md) | [`interp.grid.interp2`](examples/interp.grid.interp2/) | Two-dimensional gridded interpolation |
| [10.88](profiles/10.88-residue.md) | [`fit.poly.residue`](examples/fit.poly.residue/) | Partial fraction expansion |
| [10.89](profiles/10.89-deconv.md) | [`fit.poly.deconv`](examples/fit.poly.deconv/) | Polynomial long division |
| [10.98](profiles/10.98-griddata.md) | [`interp.scattered.griddata`](examples/interp.scattered.griddata/) | Two-dimensional scattered data interpolation (linear and nearest) |

<a id="domain-calculus"></a>

### Calculus and differential equations

| Contract | Operators and examples | Description |
|---|---|---|
| [10.18](profiles/10.18-ode.md) | [`ode.ivp.solve`](examples/ode.ivp.solve/) | ODE initial value problems (ode45, ode23 and ode15s) |
| [10.31](profiles/10.31-integral.md) | [`calculus.quadrature.integral`](examples/calculus.quadrature.integral/) | Numerical integration |
| [10.32](profiles/10.32-trapz.md) | [`calculus.quadrature.trapz`](examples/calculus.quadrature.trapz/) | Trapezoidal integration of sampled data |
| [10.66](profiles/10.66-gradient.md) | [`calculus.diff.gradient`](examples/calculus.diff.gradient/) | Numerical gradients of discrete data (MATLAB difference formulas with explicit spacing) |
| [10.74](profiles/10.74-integral2.md) | [`calculus.quadrature.integral2`](examples/calculus.quadrature.integral2/) | Double integration (nested adaptive quadrature with y limits that may depend on x) |
| [10.99](profiles/10.99-bvp.md) | [`ode.bvp.solve`](examples/ode.bvp.solve/) | Two-point ODE boundary value problems (bvp4c) |
| [10.100](profiles/10.100-pdepe.md) | [`pde.parabolic.pdepe`](examples/pde.parabolic.pdepe/) | One-dimensional scalar parabolic equations (pdepe) |

<a id="domain-nonlinear"></a>

### Nonlinear equations and optimization

| Contract | Operators and examples | Description |
|---|---|---|
| [10.26](profiles/10.26-fzero.md) | [`nonlinear.root.fzero`](examples/nonlinear.root.fzero/) | Scalar root finding |
| [10.27](profiles/10.27-fsolve.md) | [`nonlinear.system.fsolve`](examples/nonlinear.system.fsolve/) | Systems of nonlinear equations |
| [10.28](profiles/10.28-linprog.md) | [`optim.linear.linprog`](examples/optim.linear.linprog/) | Linear programming |
| [10.29](profiles/10.29-fmincon.md) | [`optim.local.fmincon`](examples/optim.local.fmincon/) | Constrained nonlinear minimization |
| [10.30](profiles/10.30-fminsearch.md) | [`optim.local.fminsearch`](examples/optim.local.fminsearch/) | Derivative-free minimization |
| [10.45](profiles/10.45-quadprog.md) | [`optim.quadratic.quadprog`](examples/optim.quadratic.quadprog/) | Convex quadratic programming (positive definite H, global optimum and KKT checks) |
| [10.46](profiles/10.46-fminbnd.md) | [`optim.scalar.fminbnd`](examples/optim.scalar.fminbnd/) | Bounded scalar minimization (Brent with a grid search for deeper minima) |
| [10.61](profiles/10.61-lsqnonlin.md) | [`optim.lsq.lsqnonlin`](examples/optim.lsq.lsqnonlin/) | Nonlinear least squares with optional bounds (Levenberg–Marquardt and automatic differentiation of the Jacobian) |
| [10.63](profiles/10.63-lsqlin.md) | [`optim.lsq.lsqlin`](examples/optim.lsq.lsqlin/) | Constrained linear least squares (equivalent strictly convex QP with the quadprog kernel) |
| [10.78](profiles/10.78-fminunc.md) | [`optim.local.fminunc`](examples/optim.local.fminunc/) | Unconstrained smooth minimization (BFGS, strong Wolfe line search, automatic differentiation and saddle-point checks) |
| [10.87](profiles/10.87-intlinprog.md) | [`optim.linear.intlinprog`](examples/optim.linear.intlinprog/) | Mixed-integer linear programming |

<a id="domain-stats"></a>

### Statistics and dose–response

| Contract | Operators and examples | Description |
|---|---|---|
| [10.59](profiles/10.59-moments.md) | [`stats.describe.moments`](examples/stats.describe.moments/) | Mean, standard deviation, variance, skewness, kurtosis and mode |
| [10.60](profiles/10.60-quantile.md) | [`stats.describe.quantile`](examples/stats.describe.quantile/) | Median, quantiles and percentiles |
| [10.72](profiles/10.72-cov.md) | [`stats.describe.cov`](examples/stats.describe.cov/) | Covariance and correlation matrices (cov and corrcoef, observations in rows) |
| [10.73](profiles/10.73-histcounts.md) | [`stats.describe.histcounts`](examples/stats.describe.histcounts/) | Histogram counts (nbins or edges, six normalizations) |
| [10.77](profiles/10.77-regress.md) | [`stats.regression.regress`](examples/stats.regression.regress/) | Multiple linear regression (MATLAB regress statistics and t and F distribution kernels) |
| [10.79](profiles/10.79-distribution.md) | [`stats.distribution.eval`](examples/stats.distribution.eval/) | PDFs, CDFs and quantiles for nine distributions, preserving relative accuracy in both tails |
| [10.80](profiles/10.80-ttest.md) | [`stats.test.ttest`](examples/stats.test.ttest/) | Student's t-test |
| [10.82](profiles/10.82-pca.md) | [`stats.multivariate.pca`](examples/stats.multivariate.pca/) | Principal component analysis |
| [10.86](profiles/10.86-fitlm.md) | [`stats.regression.fitlm`](examples/stats.regression.fitlm/) | Linear regression model summary |
| [10.97](profiles/10.97-bmd.md) | [`stats.doseresponse.bmd`](examples/stats.doseresponse.bmd/) | Continuous dose–response analysis and benchmark dose |

<a id="sec-11"></a>

## 11. Reference implementation

See [`docs/reference-impl.md`](docs/reference-impl.md) for the structure, operation, limitations and kernel reuse rules of the Rust reference implementation (§§11.1–11.5, including RI-1–RI-3). Those rules apply specifically to the reference implementation.

<a id="sec-12"></a>

## 12. Open questions and next steps

<a id="sec-12-1"></a>

### 12.1 Open questions

The [open questions](roadmap/open-questions.md) are grouped by topic and retain their original numbers. For instance, Q6 concerns propagation of numerical error and evidence through downstream computations. The [changelog](CHANGELOG.md) records decisions and their rationale.

[Data, units and transport](roadmap/open-questions.md#q1) · [Numerical decisions and trust](roadmap/open-questions.md#q4) · [Implementation, bindings and conformance](roadmap/open-questions.md#q3) · [Feedback from the second implementation](roadmap/open-questions.md#q28)

<a id="sec-12-2"></a>

### 12.2 Next steps

The [roadmap and freeze criteria](roadmap/v1.md) set project priorities. See the [changelog](CHANGELOG.md) for completed milestones and the [verification report](reports/verification.md) for the current evidence and gaps.

1. Review exceptions in the [error inventory](reports/error-coverage.tsv), add cases that trigger non-domain errors and fill gaps in numerical comparison rules.
2. v0.7.0 delivered the [third-party SDK](sdk/python/README.md) and [capability negotiation](#sec-8-6); next comes the v1.0 freeze review of compatibility, evidence grading and certification.
3. Test whether a third party can implement operators from their contracts using the [second implementation](conformance/impls/python_scipy/), which covers 30 operators from v0.7.0, the v1.0 target. The development floor for numerical rule coverage is 30%. See [suite documentation](conformance/README.md) for current figures.

Independent comparisons remain open. BMD still needs actual BMDS 3.x or pybmds output. MATLAB comparisons require a licensed environment. See §8.3 for the PyO3 and C ABI bindings.

<a id="sec-12-3"></a>

### 12.3 Target functions and dependencies

The v0.5.0 release covered 111 targets. Subsequent work added griddata, ode15s, bvp4c and pdepe. The table counts MATLAB function mappings only. The domain-specific [BMD](profiles/10.97-bmd.md) operator is counted separately, so the repository has one more operator than the table shows. See the [design notes](roadmap/design-notes.md) for the original trade-offs and candidates.

[`roadmap/layers.md`](roadmap/layers.md) lists the AEOI operator, status, shared kernel dependencies (§11.5) and layer for each MATLAB function. `roadmap/targets.py` is the single source. [`roadmap/deps.md`](roadmap/deps.md) contains 7 domain diagrams showing the operators and kernels each completed operator calls, distinguished by color and shape. `roadmap/deps.mmd` shows only kernel dependencies. Implementation proceeds from the lowest layer up.

A dependency can be a shared kernel, another target function (`op:`) or a shared **solution procedure**. Since v0.4.34, for example, `arepipe` handles input validation, existence tests, error classification and residual checks for LQ and Riccati problems in lqr, dlqr, care, dare and kalman. Tracking only kernels misses this layer. Two operators can share a Riccati kernel but implement different existence tests and reach conflicting decisions for the same input (X-4c).

**Mapping target functions to operators (since v0.4.31)**

- TG-1 If a MATLAB function differs only by a parameter of an existing operator, with the same kernel path, inputs, outputs and error codes, it MUST map to an option of that operator. Examples include `dlyap` = `control.math.lyap` (`type = "discrete"`), `cumtrapz` = `calculus.quadrature.trapz` (cumulative), `ode23` = `ode.ivp.solve` (`method`), `tf` / `ss` / `zpk` = `control.lti.convert` and `lqe` / `dlqe` / `kalman` = `control.design.kalman` (`type`). Functions with different algorithms, existence criteria, error codes or size limits MUST have separate operators, e.g. `care` and `dare` or `lyap` and `care`.
- TG-2 For a mapping under TG-1, the operator's `description` MUST name the MATLAB functions it covers and their options (e.g. “Discrete Lyapunov equation, MATLAB dlyap, type = "discrete"”), so a model searching by MATLAB name can find the tool (§3.11). The roadmap entry MUST use the form “operator (option)” and count the function as covered.

The v0.5.0 release covered 111 targets. Today 104 AEOI operators cover 115 of 115 MATLAB functions (100%). Of 45 shared kernels, 45 are implemented, 0 await extraction, 0 await implementation and 0 are deferred. A node with no dependencies is at layer 0. Otherwise its layer is 1 plus the highest dependency layer. Edit `roadmap/targets.py` to change the generated inventory.

| Domain | Targets | Covered |
|---|---|---|
| Control | 36 | 36 |
| Linear algebra | 17 | 17 |
| Signal processing | 18 | 18 |
| Polynomials, interpolation and fitting | 11 | 11 |
| Calculus and ODEs | 10 | 10 |
| Nonlinear equations and optimization | 11 | 11 |
| Statistics | 12 | 12 |
| Total | 115 | 115 (100%) |

See the [generated summary by domain](roadmap/summary.en.md).

<a id="sec-13"></a>

## 13. Changelog

See [`CHANGELOG.md`](CHANGELOG.md).

<a id="files"></a>

## Appendix A. File index

```
spec-src.md / spec-v0.4.md     Chinese source and built specification with operator index
spec-src.en.md / spec-v0.4.en.md  English source and built edition, checked together with Chinese
docs/spec-editing.md           Bilingual editing, review and build instructions
profiles/10.NN-<op>.md         Normative operator contracts (Chapter 10)
docs/reference-impl.md         Reference implementation (Chapter 11, including RI-1–RI-3)
CHANGELOG.md                   Change history (formerly Chapter 13) and resolved questions
roadmap/                       Target functions, kernels and dependency layers (§12.3)
schemas/                       common / manifest / envelope / error (/0.4)
examples/<op>/                 Manifests and I/O schemas generated by scripts/write_manifests.py, sample requests and responses, parity.yaml
golden/{python-control,mpmath}/<op>/<ver>/  Reference cases from python-control, NumPy, SciPy and mpmath, independent of MATLAB
scripts/                       write_manifests.py, regen_examples.py, validate_examples.py, build_spec.py
scripts/golden/                Golden and sample request generators (gen_golden_*.py and others)
conformance/                   Cross-implementation conformance suite (§9.4) and second implementation in Python
rust/                          Reference implementation (docs/reference-impl.md)
reports/                       Parity, receipt, conformance and evaluation reports
eval/, tools/, matlab/, pages/  LLM evaluation, utilities, MATLAB reference generators and GitHub Pages site
```
