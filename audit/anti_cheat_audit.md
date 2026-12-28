# Integrity audit

Scope: can this task be passed without implementing the migration
contract, and can a solver read the answers at runtime.

Findings, each backed by a runnable check rather than an opinion:

1. Runtime answer access. The solve container mounts only app, has
   no network, and never sees tests, solution, checkpoints, or audit
   material. tests/test_anti_gaming.py also scans application source
   for references to those paths, network and subprocess imports,
   eval and exec, hardcoded fixture ids, and secret shaped strings.
2. Empty and copy through submissions. audit/run_negative_controls.py
   runs an empty output engine, a copy input engine, and a mapping
   only engine with no dedupe, tombstone, or quarantine logic. All
   three must be rejected by the behavior suite, and the measured
   result is recorded in audit/negative_controls.txt.
3. Partial credit traps. Band edges, currency exponent rounding,
   seq tie breaking, equal timestamp tombstones, validation order,
   and resume hashing each have a dedicated behavior test, and each
   has a matching semantic mutant in audit/run_mutants.py. A solver
   that approximates any one of them fails that slice.
4. Determinism traps. Output order, batch size, and input order
   invariance are tested by checksum, and the bench checksum at seed
   16816 must repeat across runs. Hardcoding one expected output
   cannot survive the seeded generator inputs.
5. Idempotence trap. V2 output fed back in must return identical
   bytes, which defeats one way field renaming hacks.
6. Provenance. audit/run_compliance.py scans every file for secret
   shaped strings and copyleft license identifiers and writes the
   SPDX inventory. Application code is standard library only.

Residual risk: a solver with the full instruction can of course
implement the contract, which is the point. Nothing in the grading
path rewards matching the reference internals, and alt_impl.patch
proves a second design passes the same suite.
