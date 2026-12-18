# House Lights Settlement · version 15

A greenfield software engineering task to build a Python replacement of a festival box office host. The supplied GnuCOBOL batch defines the five production files. The public contract also requires journal recovery, a live admissions desk and financial reconciliation. A rolling case covers three to twenty-four dates. A later receipt can identify which venue received an earlier credit that the bank returned. That decision changes the next opening, the final payee and potentially the entire set of histories eligible for the vote.

## Release boundary

Give the candidate only `instruction.md` and `app/`. The legacy source and its sixteen sample runs are part of the public specification. The two new three-date examples differ only in one certified amount. The author’s reference implementation lives in `reference-solution/`. The two model submissions live in `proof-of-work/` with their generation and verification records. Expected outputs, live scenarios, defect patches and verification records are private. Both Dockerfiles describe runtimes and copy no project sources.

The frozen content hash is `09434b64315be73ddfd340b979ed7f5d798ddda7a36e1ee2d5e99909be8e23b0`. Compute it with `python3 -B tools/audit.py fingerprint`. This hash covers the contract, task metadata, candidate, reference, images’ build files, verifier tests, scoring table and verification tools.

## Benchmark evidence

Each model received the same candidate export for a single attempt. The verifier scored each captured application offline in a fresh Linux container. No checks were skipped. Both scores exceed the workshop target of less than 30 out of 100 and require difficulty review.

| Run and captured solution | Effort | Checks passed | Score out of 100 |
|---|---|---:|---:|
| [GPT-6.3-Astra](proof-of-work/gpt-6.3-astra-medium-20261218T070439Z/) | medium | 1,549 / 1,549 | [100.00](proof-of-work/gpt-6.3-astra-medium-20261218T070439Z/verifications/1/reward.json) |
| [GPT-6.2-Sol](proof-of-work/gpt-6.2-sol-medium-20261218T070446Z/) | medium | 1,540 / 1,549 | [99.64](proof-of-work/gpt-6.2-sol-medium-20261218T070446Z/verifications/1/reward.json) |

The two runs passed all 75 points for multi-date settlements. Sol missed nine statements in the earlier cases. The [reference runs](reference-runs/) and [single-defect controls](verifier/mutants/) provide the scoring baselines.

## What earns credit

| Case family | Cases | Points |
|---|---:|---:|
| Ordinary settlements | 12 | 5.16 |
| Large nights with 200,000 intact transactions each | 2 | 3.00 |
| Paired dates with an intact prior journal | 5 | 3.00 |
| Paired dates with two damaged journals | 14 | 11.20 |
| Live desk | 12 | 2.64 |
| Rolling signed receipts including an empty return map | 13 | 26.00 |
| Rolling settlements with unidentified returns | 13 | 49.00 |
| **Total** | **71** | **100.00** |

There are 1,549 comparisons. `verifier/scoring.yml` assigns the individual weights. Each financial file is compared byte for byte. Each required top-level JSON field has its own credit, with the previous recovery broken into seven fields too. Malformed JSON or unknown fields can invalidate the affected report. A missing output does not cancel correct siblings. Each live case checks one interaction pattern, allowing legal alternative outcomes in races. A failed or timed-out command loses the checks for that invocation. There is no minimum score gate. The two reference runs and the unmodified control each scored 100. The starter scored 0. The nine single-defect controls are documented under `verifier/mutants/`.

## Offline grading

Run the commands from this private root. Each result and export destination must be new.

```sh
docker build -t house-lights-settlement:v15 -f environment/Dockerfile environment
docker build -t house-lights-settlement-verifier:v15 -f environment/verifier.Dockerfile environment
python3 -B tools/isolated.py reference-solution ../reference-output
python3 -B tools/isolated.py app ../starter-output
python3 -B tools/export.py ../candidate-export
```

Use a fresh dedicated verifier container with a private process namespace and no network. The wrapper copies only the submitted workspace and the necessary grading files into separate trees. Its internal runner invokes the declared command `python3 verifier/tests/run_tests.py` as root. Keep private files out of the candidate container throughout. Linux host-root and dirty container starts are refused. Non-Linux runs and explicit unisolated author runs are diagnostics only.

The harness checks every assigned identity for access to protected material, runs each of 59 nightly cases and 12 live cases under distinct unprivileged identities, and reaps that identity’s remaining processes before inspecting its outputs. The outer allowance of 512 processes accommodates the verifier and the advertised candidate limit of 256. Each invocation has a 1 GiB per-process address space and a limit of 30 seconds per settlement or five seconds per live command. The verifier budget is 2,700 seconds. Offline records contain individual checks, scores, logs, the content hash and candidate file hashes.
