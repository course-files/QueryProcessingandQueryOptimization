# Query Processing and Query Optimization

Course files for **Module 4 of MIT 8107: Advanced Database Systems** (MSc Information Technology, Strathmore University). Final-year undergraduate students can follow the core path. This repository replaces the earlier *BBT3104 Lab 6 of 6: Query Optimization* material, whose MySQL and 2024 files are kept in [`legacy/`](legacy/).

| Key             | Value                                                                                                                                                                                                                                                                           |
|:----------------|:--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| **Course Code** | BBT 4106 and MIT 8107                                                                                                                                                                                                                                                                        |
| **Course Name** | MIT 8107: Advanced Database Systems (Week 10-12) and <br/>BBT 3104: Advanced Database Systems (Week 10-12)                                                                                                                                                                                                                                    |
| **Semester**    | October to December 2026                                                                                                                                                                                                                                                              |
| **Lecturer**    | Allan Omondi                                                                                                                                                                                                                                                                    |
| **Contact**     | aomondi@strathmore.edu                                                                                                                                                                                                                                                          |
| **Note**        | The lecture contains both theory and practice.<br/>This repository forms part of the practice.<br/>It is intended for educational purposes only.<br/>Recommended citation: [BibTex](https://raw.githubusercontent.com/course-files/QueryProcessingandQueryOptimization/refs/heads/main/RecommendedCitation.bib) |

## What is in this repository

One core lab (3 hours) and one MSc extension lab (2 hours)

| Path | Purpose |
|---|---|
| [`lab-a-core/LAB_A_MANUAL.md`](lab-a-core/LAB_A_MANUAL.md) | **Lab A** (core, 3 hours). A generated shop database called `Soko`. Reading plans, statistics, scans, joins, wrong estimates and fixes. |
| [`lab-b-msc-extension/LAB_B_MANUAL.md`](lab-b-msc-extension/LAB_B_MANUAL.md) | **Lab B** (MSc, 2 hours). The real IMDb data and the Join Order Benchmark. q-error, join estimates, search-space counting, join order. |
| [`submission/`](submission/) | The two files a student completes and hands in. |
| [`tools/`](tools/) | Python helpers: `collect_evidence.py` and `check_submission.py` (Lab A), `check_lab_b.py`, `q_error.py`, `join_graph.py` (Lab B), and `soko_params.py`. |
| `Internet-Movie-Database--IMDb/`, `Join-Order-Benchmark-queries/` | Table definitions, load scripts and the 113 JOB queries for Lab B. |
| `docker-compose.yml`, `config/` | The PostgreSQL container and its settings. |

The lab manuals name the slides that explain each part, and the slides name the lab part that applies them. The table on slide 121 lists every link.

## Quick start (Lab A)

**Windows note.** If a command fails with `$'\r': command not found`, or a script reports bad interpreter, Windows has added carriage returns to a script or to your .env file. Run `git add --renormalize .`, or remove them with `sed -i 's/\r$//' scripts/*.sh .env` followed by `chmod u+x scripts/*.sh`.

The psql commands in this lab read SQL files that are mounted into the container and are not affected by this problem. The Python tools are also not affected when you run them as `python tools/....` Only scripts that are run directly, as `./name.sh` or `./name.py`, can fail.

```bash
git config core.autocrlf input
find . -type f -not -path './.git/*' \( -name '*.sh' -o -name '*.sql' -o -name '*.py' -o -name '*.yml' -o -name '*.md' -o -name '*.csv' -o -name '.env' \) -exec sed -i 's/\r$//' {} +
```

You need Docker Desktop (or Docker Engine) and Python 3.10 or later.

```bash
python tools/make_env.py          # once: creates your private .env with random passwords
docker compose up -d
docker compose ps
```

Wait until the container is `healthy`, then follow [`LAB_A_MANUAL.md`](lab-a-core/LAB_A_MANUAL.md) from Part 0. The manual explains the per-student seed: your student number decides the exact data you generate, so every student has different numbers and cannot copy another student's answers.

When you finish, run:

```bash
python -m venv .venv
pip install -r requirements.txt
python tools/collect_evidence.py
python tools/check_submission.py --student <your student number>
```

Then complete `submission/lab_a_submission.md` and hand it in with `submission/evidence.json`. The check script gives you the automatic marks at once. The written answers are marked by the lecturer.

## Quick start (Lab B, MSc students)

Lab B needs the IMDb data, which is a 1.26 GB download that you should start before the session:

<http://event.cwi.nl/da/job/imdb.tgz>

The older address `homepages.cwi.nl/~boncz/job/imdb.tgz` no longer works. Extract the archive, point `IMDB_DATA_DIR` at the folder, and follow [`LAB_B_MANUAL.md`](lab-b-msc-extension/LAB_B_MANUAL.md). Loading, indexing and analysing took about 2.5 minutes on the author's test server. Allow more on a laptop.

## Which PostgreSQL version?

Read this before you trust any number.

* The container uses `postgres:19`, which is the current release at the time of writing.
* The author tested **everything on PostgreSQL 16.16**. Every plan, cost and timing quoted in the slides and manuals was measured there.
* Features that arrived in PostgreSQL 17, 18 and 19 (B-tree skip scan, asynchronous I/O, `pg_plan_advice`, `EXPLAIN (IO)`, the native anti-join for `NOT IN`, JIT off by default) are described from the release notes and documentation. They were **not run**. The slides and manuals say so each time. Lab B Part 5 is marked untested for that reason, and its answers are not checked automatically.
* The `docker-compose.yml` file and the Docker image were not run by the author either. If the container does not start, report the first error from `docker compose logs postgres`.
* Estimated rows, costs and plan shapes can differ between versions. The checks use tolerances for that reason, and the lab asks you to explain what you see rather than match a printed number.
* Timings depend on your machine, on whether the cache is warm, and on Docker on Windows. Compare timings with each other on your own machine, not with the slides.

## Academic integrity

Each student's data comes from their own student number, and the check script verifies the evidence against that number. The written answers must be your own. Sharing a database dump, an evidence file, or answers counts as misconduct.

## Recommended citation

Omondi, A. O. (2026). *MIT 8107 - Query Processing and Query Optimization* (v2.0) [Source code]. https://github.com/course-files/BBT3104-Lab6of6-QueryOptimization

Earlier version: Omondi, A. O. & Kirui, J. C. (2024). *BBT3104-Lab6of6-QueryOptimization* (v1.3).

## Acknowledgments

Initial code has been sourced from **[join-order-benchmark](https://github.com/gregrahn/join-order-benchmark)** by [Greg Rahn](https://github.com/gregrahn), [Moritz Eyssen](https://github.com/mrzzzrm), [maahl](https://github.com/maahl), and [Max Halford](https://github.com/MaxHalford).

Additional code has also been sourced from **[learnedcardinalities](https://github.com/andreaskipf/learnedcardinalities)** by [Andreas Kipf](https://github.com/andreaskipf)

## References

Kipf, A., Kipf, T., Radke, B., Leis, V., Boncz, P., & Kemper, A. (2019). Learned cardinalities: Estimating correlated joins with deep learning. 9th Biennial Conference on Innovative Data Systems Research (CIDR ‘19), CA, USA. https://arxiv.org/abs/1809.00677


Leis, V., Radke, B., Gubichev, A., Mirchev, A., Boncz, P., Kemper, A., & Neumann, T. (2018). Query optimization through the looking glass, and what we found running the Join Order Benchmark. _The VLDB Journal, 27_(5), 643–668. <https://doi.org/10.1007/s00778-017-0480-7>

## Handling passwords and other sensitive settings

No password is stored in this repository. The environment follows these rules:

| Rule | How it is applied here |
|---|---|
| Secrets live outside the code | `docker-compose.yml` and every Python tool read them from `.env` (or from real environment variables, which win over the file). |
| The template is committed, the secret file is not | `.env.example` is committed and has no secrets. `.env` is created on your computer by `tools/make_env.py` and is ignored by git. |
| Strong, unique values | `make_env.py` draws 24-character passwords from Python's `secrets` module. Every student has a different password. |
| Least exposure | The file is created with mode 600 on Linux and macOS. PostgreSQL and pgAdmin are published on `127.0.0.1` only, so other computers on the network cannot connect. |
| Fail closed | There is no default password. Compose refuses to start and the tools stop with a clear message when the password is missing. |
| Check before you commit | `python tools/check_secrets.py` fails if a literal password, a private-key header, or a value from your own `.env` appears in a tracked file. |

Two cautions. First, `docker compose config` prints the resolved values, including the password, so do not paste its output anywhere. Second, a password that was ever committed stays in the git history even after the file is corrected. The old lab password of the 2024 version was removed from the files, but it is still in the history. Treat it as public, never reuse it, and change it wherever it was used. For a shared or cloud deployment, replace `.env` with a secrets manager (Docker or Kubernetes secrets, or a vault service); the tools would then read the same variable names.
