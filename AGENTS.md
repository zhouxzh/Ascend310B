# AGENTS.md - Ascend310 Repository Operating Guide

## Scope and precedence

These rules apply to the whole repository. A deeper `AGENTS.md` overrides this
file for its subtree. Read the applicable instructions before editing code,
documentation, generated material, or board assets.

## Repository map

| Area | Purpose | Source of truth |
| --- | --- | --- |
| `README.md` | Repository entry point and executable operating instructions | Repository root |
| `src/book/` | Theory/tutorial manuscript source | Markdown |
| `src/experiment/` | Practical case manuscript source | Markdown |
| `src/appendix/` | Appendix manuscript source | Markdown |
| `samples/` | Runnable code, setup scripts, case-specific engineering docs, and validation records | Source files and Markdown |
| `docs/` | Repository governance, release policy, environment matrix, and cross-project audits only | Markdown |
| `docs/` in a sample | Numbered case-specific engineering plans, troubleshooting, and validation records | Markdown |
| `src/.vuepress/` | Site navigation and presentation configuration | TypeScript/config |
| `latex/` | PDF assembly and generated outputs | `book.tex` and `manual-*.tex` are maintained source files |
| `notebook/` | Auxiliary learning materials | Source notebooks/scripts |
| `tools/dsh-plugin-ascend310b-debug/` | DSH plugin for Ascend 310B board diagnosis and controlled execution | Node ESM source; machine-local helpers stay outside this repository |
| `tools/dsh-plugin-ascend310b-writing/` | DSH native writing plugin for Ascend 310B | Node ESM Host tools and shared writing skills; no MCP server |
| `tmp/` | The only repository-local temporary working directory | Tracked `README.md`; generated contents ignored |

The DSH writing plugin is bundled under `tools/dsh-plugin-ascend310b-writing/`.
It and the ChatGPT/Codex plugin under `tools/chatgpt-plugin-ascend310b-writing/`
share the same writing skills. DSH exposes its own native Host tools, whereas
the ChatGPT/Codex plugin uses MCP; they do not need identical file layouts or
protocol adapters. Project-level DSH skill snapshots live under `.dsh/skills/`.

## Root docs contract

The root `docs/` directory is maintainer-facing repository documentation. It is
not part of the learner-facing tutorial, is not included in VuePress, and must
not duplicate content owned by `src/`, `samples/`, or `tools/`.

### What root docs owns

Root `docs/` owns only cross-project information that cannot belong to one
chapter, one case, or one implementation directory:

- repository structure and directory ownership;
- documentation ownership and placement rules;
- release process and publication checklists;
- the supported environment/compatibility matrix at summary level;
- time-stamped cross-project audit conclusions.

### What root docs must not contain

Root `docs/` must not contain:

- chapter, case, or appendix tutorial content;
- runnable commands whose primary purpose is operating one sample;
- case-specific architecture, deployment, API, model, validation, or
  troubleshooting documents;
- raw terminal logs, screenshots, test output, datasets, model files, or
  binary evidence;
- plugin implementation/API documentation;
- copies of text or tables owned by another directory.

Root docs may link to the canonical owner in `src/`, `samples/`, or `tools/`,
but must not reproduce or become the operational source for that content.

### Fixed root docs structure

Keep the root documentation structure small and stable:

```text
docs/
├── README.md
├── governance/
│   ├── repository-structure.md
│   └── documentation-ownership.md
├── release/
│   ├── release-checklist.md
│   └── environment-matrix.md
└── audits/
    └── YYYYMMDD-<scope>.md
```

Rules:

- `docs/README.md` is the only root documentation index.
- `governance/` holds stable repository and documentation ownership rules.
- `release/` holds living release and compatibility documents.
- `audits/` holds dated, cross-project audit summaries only.
- Do not add another root-level Markdown file or another subject directory
  without an explicit documentation-structure decision.
- Do not add deeper nesting unless a dated audit has several unavoidable files;
  link to those files from the corresponding audit summary.

### Canonical ownership elsewhere

Place content by its primary owner, not by file type:

| Content | Canonical location |
| --- | --- |
| Theory, experiments, appendices, learner instructions | `src/` |
| Case run commands and case-specific engineering docs | `samples/caseN/docs/` |
| Raw case evidence that the user explicitly asks to retain | `samples/caseN/docs/evidence/` or an explicitly designated external archive; never root `docs/` |
| Runnable implementation and tests | `samples/caseN/` |
| DSH plugin code and plugin-specific docs/data | `tools/` |
| Generated site, presentation HTML, LaTeX, PDF | generated output directories; never root `docs/` |

Case review reports belong to their case under `samples/caseN/docs/`.
Command matrices and plugin installation records belong under `tools/`.
A cross-case audit summary may remain in `docs/audits/`, but its raw evidence
must remain with the owning sample or outside the repository.

For the palmprint workbench, runtime modules use the `palmprint_` prefix:
`palmprint_service.py`, `palmprint_benchmark.py`, and
`scripts/run_palmprint_service.sh`. Do not introduce new runtime or public
document names using an unexplained `case4` label. The canonical book source
`src/experiment/case4.md` is the fixed fourth-case entry used by the book
converter and VuePress sidebar; keep its tutorial self-contained rather than
renaming it or making it depend on other repository Markdown files.

## Frozen textbook naming

Treat the following names as the public, frozen names of the textbook. Do not
rename a chapter, case, appendix, or paired presentation without an explicit
user request. Use the exact punctuation shown here: `第N章：`, `案例 N：`, and
`附录 N：`. Practice-case titles use pure Chinese task names; do not add
hardware-model prefixes, English subtitles, or acronyms.

When a frozen name changes, update every surface in one scoped change:

- the source frontmatter or H1 in `src/book/`, `src/experiment/`, or
  `src/appendix/`
- `src/.vuepress/sidebar.ts`
- the relevant index in `src/book/README.md`, `src/experiment/README.md`, or
  `src/appendix/README.md`
- `src/presentation/README.md` and the relevant Marp deck when a paired
  presentation exists

Never rename only the sidebar, only the page title, or only one index.

### Theory chapters

| Source | Frozen title |
| --- | --- |
| `src/book/chapter1.md` | 第1章：边缘计算基础 |
| `src/book/chapter2.md` | 第2章：CANN软件栈 |
| `src/book/chapter3.md` | 第3章：PyTorch模型迁移 |
| `src/book/chapter4.md` | 第4章：PyACL应用开发 |
| `src/book/chapter5.md` | 第5章：MindSpore应用开发 |
| `src/book/chapter6.md` | 第6章：DVPP图像与视频处理 |
| `src/book/chapter7.md` | 第7章：自定义算子开发 |
| `src/book/chapter8.md` | 第8章：性能分析与优化 |
| `src/book/chapter9.md` | 第9章：模型量化 |
| `src/book/chapter10.md` | 第10章：AI项目工程化与交付 |

### Practice cases

| Source | Frozen title |
| --- | --- |
| `src/experiment/case1.md` | 案例 1：智能考勤机 |
| `src/experiment/case2.md` | 案例 2：目标跟踪检测 |
| `src/experiment/case3.md` | 案例 3：智能电子琴 |
| `src/experiment/case4.md` | 案例 4：掌纹识别 |
| `src/experiment/case5.md` | 案例 5：智能数据采集分析仪 |
| `src/experiment/case6.md` | 案例 6：智能小车 |
| `src/experiment/case7.md` | 案例 7：智能相册 |
| `src/experiment/case8.md` | 案例 8：实时手势识别 |
| `src/experiment/case9.md` | 案例 9：智能聊天机器人 |

### Appendices

Public appendix numbers follow the reading order below. Keep the existing source filenames and public URLs when updating that order.

| Source | Frozen title |
| --- | --- |
| `src/appendix/appendix1.md` | 附录 1：开发板环境 |
| `src/appendix/appendix2.md` | 附录 2：Ubuntu 教程 |
| `src/appendix/appendix3.md` | 附录 3：Python 基础 |
| `src/appendix/appendix7.md` | 附录 4：ROS2 基础 |
| `src/appendix/appendix4.md` | 附录 5：Vibe Coding 基础 |
| `src/appendix/appendix5.md` | 附录 6：昇腾310B写作插件 |
| `src/appendix/appendix6.md` | 附录 7：昇腾310B调试插件 |
| `src/appendix/appendix11.md` | 附录 8：COCO目标检测器基准与选型 |
| `src/appendix/appendix8.md` | 附录 9：工具箱与 FAQ |
| `src/appendix/appendix10.md` | 附录 10：实验异常解析 |
| `src/appendix/appendix9.md` | 附录 11：CANN 升级 |

## Documentation release and live review policy

- Use original result images from the matching run for textbook and slide
  screenshots. Do not substitute a reconstruction or a command window. Explain
  commands and success criteria in text. Preserve the original data and verify
  the model, run and image before publication. Captions and legends must tell
  readers what they see and how to interpret it in plain language. Keep file
  names, paths and implementation identifiers out of captions and legends.

The textbook has three public domains and two deployment targets built from the same VuePress and Marp sources.
Both sites serve from `/`. The canonical domains and build targets are in
[`scripts/site-config.mjs`](scripts/site-config.mjs).

| Public site | Hosting and publication | Local build output |
| --- | --- | --- |
| [310b.cn](https://310b.cn/) | Tencent Cloud Nginx reading site. Publish through the SSH workflow in the repository README. | `pnpm docs:build:310b` → `dist/310b/` |
| [310b.com.cn](https://310b.com.cn/) | Cloudflare HTTP 302 redirect to `https://310b.cn`, preserving request path and query string. | Shares the Tencent Cloud release. No separate build. |
| [310b.asia](https://310b.asia/) | Custom domain for GitHub Pages. A push to `main` runs [Deploy GitHub Pages](.github/workflows/deploy-pages.yml). | `pnpm docs:build:github` → `dist/github/` |

- The public Nginx site serves `/var/www/310b.cn/current`. Keep the active
  release and the retained fingerprinted assets available when switching
  versions. The compatibility rules in
  [`scripts/nginx-310b-site.conf`](scripts/nginx-310b-site.conf) redirect legacy
  `/Ascend310B/` paths on `310b.cn` and serve assets still requested by old pages.
  Keep SSH configuration and credentials outside the repository.
- Keep `310b.cn` access and error logs on the Tencent Cloud server in
  `/var/log/nginx/310b.cn/access.log` and `/var/log/nginx/310b.cn/error.log`.
  The `/etc/logrotate.d/310b.cn-nginx` rule rotates them daily and retains
  archives for 200 days. The original Nginx log backup is under
  `/var/backups/310b.cn/`. Preserve restricted access to both locations.
  Do not enable Tencent Cloud CLS or migrate these logs to a paid service
  without explicit user approval.
- Every authorized textbook push to `main` must update both targets from the
  same commit. Verify the local source and both builds before pushing. After
  pushing, monitor the Pages workflow for that SHA and deploy the corresponding
  `dist/310b/` via `pnpm docs:deploy:310b --dry-run` and `pnpm docs:deploy:310b`.
  GitHub Actions only deploys Pages. The publisher must also complete the
  Tencent Cloud SSH deployment. Keep credentials outside Git.
- Check the homepage, changed pages, links, assets and copyright on both sites.
  Verify the redirect separately with a nested page and a query string.
  Confirm the Pages workflow SHA and the active Nginx release. If either fails,
  report which site is stale and retry that target from the same source.
- Preserve the textbook's first year (2025) in the footer. Use the current
  calendar year in Asia/Shanghai as the end year on both sites.

### Current edition credits and article dates

- On both sites, every existing VuePress 贡献者 field must show only 周贤中.
  Keep the homepage and author profile without that field. Preserve the
  complete Git history, contributor identities, and repository acknowledgments.
  Revisit this display policy only when the author requests a new edition.
- Keep the display override in `src/.vuepress/config.ts`. Derive publication
  and update times from the earliest and latest Git author timestamps for
  each source, following renames (`git log --follow --format=%at -- <file>`).
  Use Asia/Shanghai for visible dates and times and the same instants in HTML
  metadata. Do not use manual dates, file mtimes or build time as substitutes.
- Keep `fetch-depth: 0` in the Pages workflow and full history on the local
  builder. Never truncate the history in a subsequent fetch. Both builds
  must pass the edition checks in `scripts/check-site.mjs`. Before release
  compare both outputs against Git. After deployment repeat the checks on
  the public pages of both sites, including section indexes. Verify the
  redirect separately. Marp slides have their own attribution conventions.

- The domestic site `310b.cn` is an online reading site. Its filing does not
  allow file download services. Do not host downloadable publication files
  there, serve them through redirects or proxies, or add buttons or direct
  links to textbook PDF downloads, including historical PDF archives.
- GitHub Releases is the separate distribution channel for downloadable PDFs.
  The GitHub repository README and its GitHub Pages site may link to releases.
  Keep clearly labeled historical versions in the GitHub repository README.
- Before deploying `310b.cn`, run its normal build and check that its output
  contains neither publication downloads nor direct PDF download links.

- Run the relevant local build and automated checks before publication. When
  Marp sources change, build and check the static decks as part of that work.
- Review textbook pages on desktop (1440×1000) and tablets in landscape
  (1024×768) and portrait (768×1024). Phone layouts are outside review scope.
- Publish when the user authorizes release, unless the user requests a local
  review for that task. The default human review takes place on the live
  `310b.cn` pages after publication. Give the user direct links to the changed
  pages. A successful local build alone does not authorize a push.

## Agent instruction files

`AGENTS.md` is the canonical project instruction file. This repository
intentionally does not keep a separate `CLAUDE.md`; do not recreate it. Put
shared project rules in `AGENTS.md`. DSH loads `$DSH_HOME/AGENTS.md` and, while
walking from the project root to the session working directory, the existing
`AGENTS.md` base files followed by their local overlays. A single `AGENTS.md`
is sufficient for DSH.

## Standard development lifecycle

```mermaid
flowchart LR
    accTitle: Ascend310 development workflow
    accDescr: Local development builds and validates source artifacts before a scoped board deployment and hardware verification.

    inspect["Inspect instructions and dirty tree"] --> implement["Implement focused source change"]
    implement --> local["Run local syntax, unit, and frontend checks"]
    local --> review["Review diff, links, hashes, and asset boundaries"]
    review --> sync["Deploy only approved files to board"]
    sync --> board["Run board API, camera, ACL, and UI checks"]
    board --> record["Record evidence and update source documentation"]
```

1. Read the applicable `AGENTS.md`, inspect `git status`, and identify existing
   user changes before editing.
2. Prefer the repository's established helpers, data structures, and test
   patterns. Keep changes narrow and preserve unrelated work.
3. Build and test what can run locally. Do not infer board behavior from local
   results.
4. Before deployment, verify generated frontend assets, model metadata, paths,
   and checksums. Never synchronize large assets by accident.
5. Perform CANN, ATC, ACL, OM, V4L2, camera, and NPU checks only on an Ascend
   board with its intended conda and CANN environments active.
6. Record only measured results. Separate conversion evidence, numerical
   consistency, recognition accuracy, performance, and UI smoke evidence.

## Local development boundary

- The local workspace is a development controller, not an Ascend device.
- Never install or run CANN, PyACL runtime checks, ATC conversion, OM inference,
  `npu-smi`, DVPP, or hardware camera tests locally.
- Local work may include Python syntax checks, pure-Python unit tests, React
  tests, Vite builds, static ONNX checks, and explicit safe checkpoint export
  when the user authorizes it and no board-only component is invoked.
- Do not treat a missing local package such as `cv2`, `acl`, or a board runtime
  as a code failure. Run the affected test on the board and report the local
  limitation explicitly.
- Use `apply_patch` for manual edits. Do not overwrite or revert unrelated
  user changes, generated output, model assets, or data.

## Repository-local temporary workspace

The repository has exactly one temporary workspace: `tmp/`. It exists so the
human can inspect intermediate files and see what an agent or build command
produced. Do not hide project intermediate data in an external or OS temporary
directory.

Use task-specific subdirectories:

```text
tmp/
├── README.md
├── presentation-build/
├── downloads/
├── test-runs/
└── package-staging/
```

Rules:

- `tmp/README.md` is tracked; all other `tmp/` contents are ignored by Git.
- Use a descriptive subdirectory for every task. Do not put loose files directly
  in `tmp/`.
- Reuse a task directory when the same operation runs again, and remove stale
  contents once they are no longer useful.
- Do not create `.tmp/`, `scratch/`, or a second root-level temporary directory.
- A transient file suffix such as `target.json.tmp` is allowed for atomic
  same-directory replacement. It is a file, not a temporary directory, and must
  be renamed or removed before the operation finishes.
- Unit-test frameworks and browser engines may use isolated OS-managed temporary
  storage for their own ephemeral state. Those directories must be created with
  a unique name and removed automatically; they must not hold project artifacts.
- Never store durable models, datasets, release artifacts, secrets, personal
  data, or completed evidence packages in `tmp/`. Publish durable artifacts to
  Hugging Face or GitHub Releases and commit only metadata, checksums, and
  retrieval instructions.
- A Git worktree is not temporary build data. Keep worktrees outside this
  checkout at `D:\Github\Ascend310-worktrees\<branch-slug>\`.
- Board-only evidence stays in the board's case `docs/evidence/` directory; commit a
  small reviewed summary under `samples/caseN/docs/` only when required.

## Evidence-driven hypothesis and empirical validation

- Treat documentation, model cards, product-family names, and vendor examples
  as prior evidence, not as an exhaustive compatibility whitelist. If a source
  describes an Atlas family without spelling out every 310B SKU, the missing
  SKU is **unknown**, not proof of unsupported hardware. Form a falsifiable
  hypothesis and test it on the target board before making a categorical claim.
  The Ascend `npu-smi` reference explicitly maps Atlas 310B1 to 20T and 310B4
  to 8T; use that documented family mapping as valid prior evidence while still
  testing the selected software/model stack on the actual board:
  <https://www.hiascend.com/document/detail/zh/Atlas%20200I%20A2/23.0.0/re/npu/npusmi_009.html>.
- Label evidence explicitly as `documented`, `inferred`, `observed-pass`,
  `observed-fail`, or `untested`. A documentation omission, a missing loader,
  or an untried model format must not be recorded as `unsupported` by itself.
  Conversely, a passing import or example does not prove end-to-end NPU
  inference; capture the actual backend, device, operator path, and output.
- Use a progressive experiment loop: state the hypothesis and expected signal,
  run the smallest non-destructive smoke on the target (runtime import,
  device/context creation, one representative model operation), inspect logs
  and device counters, then expand to API, accuracy, and performance tests.
  Record the exact software/model/hardware tuple and update the hypothesis from
  the observation. Do not let a failed first loader attempt become a universal
  claim about the framework or all models.
- When the documented product family and the target hardware make a route
  plausible, prefer a bounded smoke test over prolonged semantic debate. Mark
  the run as exploratory until its evidence gates pass, but do not refuse the
  experiment solely because a page uses a broader product label or omits a
  model name.
- The system-provided examples establish a known-good baseline, not the only
  models that MindSpore, MindSpore Lite, ACL, or CANN can run. New checkpoints
  and formats may be evaluated through an explicit adapter or an isolated
  experiment directory. Keep package and system-change restrictions, hashes,
  contracts, and rollback requirements unchanged while exploring them.
- Evaluate model support as separate layers: hardware/runtime initialization,
  framework version, architecture or loader, weight format and tokenizer,
  operator graph, memory budget, and end-to-end generation. A model absent from
  the bundled examples may still pass through a generic loader or a conversion
  path; a failure at one layer must be reported at that layer rather than
  treated as proof that the framework only supports its shipped examples.
- Record Python import origins and user-site policy before judging a runtime.
  On board images, a validated MindSpore/MindNLP wheel may live in the active
  user's site while a different conda copy is present. `PYTHONNOUSERSITE=1` can
  therefore create a false missing-loader result; compare the isolated and
  actual launch environments explicitly instead of silently treating them as
  the same installation.
- Treat full MindSpore and MindSpore Lite as separately versioned runtimes.
  Check their ABI and import order in fresh processes; an undefined-symbol
  error from mixing releases is an environment mismatch for that combination,
  not evidence that the Atlas/310B hardware or external models are unsupported.
- A negative result is scoped to the tested combination (model revision,
  loader/runtime version, CANN/driver/firmware, SoC, inputs, and command). Use
  `blocked` or `unknown` when a prerequisite was not tested, and reserve
  `unsupported` for a documented incompatibility or a reproducible failure
  after the relevant supported paths were exercised.
- Bold hypotheses never justify unsafe changes: do not flash firmware, replace
  CANN, install prohibited frameworks, or enable CPU/cloud fallback merely to
  obtain a passing result. Preserve fail-closed behavior and the separation of
  diagnostic, smoke, numerical, quality, and performance evidence.

## Palmprint workbench architecture

- The runtime is FastAPI plus the prebuilt React/Vite bundle in `frontend/dist`.
  The board does not need Node.js.
- `app.py` remains the process entry point:
  `python app.py --host 0.0.0.0 --port 7860`.
- The teaching API and React UI execute NPU models only. CPU, EDCC, and origin
  baselines stay in `palmprint_tools/offline/`; a model without a matching task
  adapter must not be forced through an NPU route.
- The whole workbench has one `test` teaching context. It is not a feature
  switch and must not alter model availability, palm-gate execution, threshold
  semantics, or result type.
- `models/registry.json` is the runtime teaching catalog. A model is selectable
  for a task when its adapter, input/output contract, files, SoC, and CANN are
  compatible. Numerical, dataset, and performance outcomes are displayed
  separately and do not act as selection whitelists.
- `candidate_manifest.json` retains provenance, artifacts, task contracts,
  validation results, and known issues. File or test-result status must never be
  rewritten without evidence.
- Use the NPU template namespace
  `<model_id>__npu__<precision>` exactly. Never add a CPU or legacy namespace
  fallback.
- Keep camera preview polling serial. Prefer MJPG, set a small V4L2 buffer,
  expose actual capture dimensions, and close the device when preview or a task
  ends.

## Model and asset workflow

1. Add or correct candidate metadata in `candidate_manifest.json`: source,
   revision, download method, license status, task type, modality, input/output
   contract, training domain, artifact hashes, and `N/A` reasons.
2. Keep model checkpoints, ONNX files, OM files, datasets, templates, and run
   reports out of Git unless a small checked-in fixture is explicitly intended.
3. Verify a downloaded asset by bytes and SHA-256 before export or conversion.
   Do not call a remote link, an LFS pointer, or an unverified file a model.
4. Export and validate ONNX with the model-specific input/output contract.
   Classifiers, ROI models, detectors, segmenters, two-input networks, vein
   models, and opaque SDKs must not be forced through the embedding adapter.
5. Run ATC and ACL only on the board. Record the exact CANN version, ATC
   parameters, generated OM size/SHA-256, logs, and failure cause.
6. Treat these as separate gates: artifact integrity, ONNX contract, ATC result,
   ACL smoke, numerical consistency, task accuracy, and performance. A passed
   numerical smoke is not an EER/AUC/Rank-1 or latency result.
7. Do not automatically copy board-generated OM files back to the local
   controller. Copy them only on an explicit request, then verify SHA-256 and
   keep them ignored by Git.
8. Case publication tests must acquire code from a public GitHub repository at
   an exact commit and models from the textbook Hugging Face repository's
   `main` branch (using `hf-mirror.com` by default on the board). Record the
   model file hashes and observed source revision with the test evidence.
   Do not treat `scp`/`rsync` copies
   of author-local source, checkpoints, ONNX/OM files, datasets, or tokenizers
   as reproducible release evidence; an explicitly labeled offline bundle must
   carry source, revision, bytes, SHA-256, and license.

For a board-side CompNet campaign, use the candidate-specific commands rather
than the legacy static model as a proxy:

```bash
python prepare_models.py check-compnet-variants --variant all
python prepare_models.py convert-compnet-variants --variant all --precision both
python palmprint_benchmark.py compare --model compnet_tongji_600 \
  --precision mixed_fp16 --dataset tongji --spectrum B --samples 100 --threads 1
python palmprint_benchmark.py performance --model compnet_tongji_600 \
  --backend npu --precision mixed_fp16 --image <roi-image> \
  --warmup 50 --loops 500 --repeats 5 --threads 1
python palmprint_benchmark.py evaluate --model compnet_tongji_600 \
  --backend npu --precision mixed_fp16 --dataset tongji --threads 1
```

Run each eligible CompNet variant independently. Keep the resulting
`docs/evidence/runs/` files on the board as evidence; they remain ignored by Git.

## Board repository and case layout

- Clone the GitHub repository directly into `~/Ascend310B`. Keep the same
  tree locally and on both boards. Configure plugin workdir as
  `/home/HwHiAiUser/Ascend310B`. Resolve paths before writing. Only the
  repository and the fixed peripheral evidence path `/tmp/ascend310b-debug/`
  are allowed task roots. Never fall back to the home directory.
- Start in `~/Ascend310B/samples/caseN/`. Each case exposes
  `python scripts/download_models.py` and, for datasets,
  `python scripts/download_datasets.py`. Locate the case from the script file.
  Require neither --case nor --output. Share helpers under samples/common/.
  Verify existing entry points and flags before documenting or running them.
- Detect the board tier for runtime downloads. Support --tier 8T/20T,
  --onnx, --all, --list, --missing-only and offline --check. On the controller
  use --all for the complete case. Routine model downloads follow the textbook
  HF repository's `main` branch and verify size and SHA-256 against the case
  manifest. Routine classroom dataset downloads likewise follow the textbook
  HF dataset repository's `main` branch, using published indices for upstream
  assets where applicable. Record exact revisions only for historical experiment evidence and
  reproducible publication validation.
- Download, export, convert and load within the same case. Use models/onnx/,
  models/om/8T/, models/om/20T/, models/checkpoints/, models/tokenizer/,
  models/configs/ and models/manifest.json. Use one `data/` directory for
  teaching, training and evaluation data (including downloaded archives) and
  persistent application state (databases, registrations, templates, and
  associated captures). Organize its contents by dataset or business purpose;
  do not create separate `dataset/` or `datasets/` directories. Use `outputs/`
  for generated application artifacts;
  and `docs/evidence/` for raw validation, benchmark and diagnostic evidence.
  Reviewed summaries belong in numbered documents under `docs/`. Do not create
  case-level `reports/` or `tmp/` directories. Create
  directories only when needed. Keep one canonical location per asset and
  use the repository-level `tmp/` for temporary work. Keep one engineering
  document index at `docs/README.md`. See `samples/CASE_LAYOUT.md` for the
  case directory contract. Track manifests and ignore binary assets.
  Keep tiers, sensor types and test runs distinct in the evidence.
- Inspect services and preserve previous assets and reports before migration.
  Never remove a legacy deployment automatically.

## Unified Python environment

All Ascend 310B cases use one freshly created, user-owned conda environment:

```text
name: ascend
Python: 3.9.25
ABI: cpython-39-aarch64-linux-gnu
```

- Case services, tests, model scripts, and Web backends must run in `ascend`.
- Do not fall back to `base` for case execution; `base` is limited to system
  diagnosis and explicit troubleshooting.
- Do not use `pip install --user`. Set `PYTHONNOUSERSITE=1` in case launch
  scripts and tests so `~/.local` cannot silently satisfy dependencies.
- CANN, NPU driver, firmware, and system tools remain board-owned and must not
  be copied into the conda environment.
- The debug plugin and `ascend310b-env-check` skill must validate the
  environment name, Python/ABI, user-site isolation, PyACL import, and full
  package coverage.
- Before the first deployment to a board, create a fresh user-owned `ascend`
  environment with Python `3.9.25` from a reviewed lock/requirement set. Record
  the former environment as `ascend-legacy-<date>` only after confirming that
  no identified service process uses it; this is rollback material, not a
  second case environment.
- Keep case-specific environments only as rollback material until every case
  passes on a matching NPU driver/CANN combination. After full acceptance,
  generate a lock file, remove duplicate environments, and clean user-site
  Python packages through a separately reviewed migration.
- CANN 8.0.RC3 official installation documentation supports Python 3.7.x
  through 3.10.x. This repository chooses the already validated Python 3.9.25
  for stability; a passing local Python 3.11 experiment does not override the
  official matrix.
- 8T and 20T share the same environment name but retain independent board
  evidence.

## Ascend 310B board deployment

- Classify results by NPU model and compute tier, not by board name or IP.
  `Ascend310B4 / 8T`, `Ascend310B1 / 20T`, and every other observed 310B
  combination are separate evidence sets and must never be merged or ranked.
- Run services directly from the case directory. Before updating a checkout,
  inspect the origin, worktree, service PID and assets. Use fast-forward only
  for routine updates and never switch a live checkout underneath a service.
- A reproducible deployment obtains source from a public GitHub fixed commit
  and models from the textbook Hugging Face repository's `main` branch,
  recording the observed revision and artifact hashes. A local uncommitted checkout
  may be used only as an explicitly labelled offline/debug bundle; it is not
  release evidence.
- Build the frontend locally before deployment:

  ```bash
  cd frontend
  npm ci
  npm test
  npm run build
  cd ..
  ```

- On the board, activate CANN and conda in the same shell that launches a
  service. Verify the current case directory and tier.

  ```bash
  source /usr/local/miniconda3/etc/profile.d/conda.sh
  conda activate ascend
  export PYTHONNOUSERSITE=1
  source /usr/local/Ascend/ascend-toolkit/set_env.sh
  cd /home/HwHiAiUser/Ascend310B/samples/case4
  export PALMPRINT_ROOT="$PWD"
  python -c "import cv2, acl; print(cv2.__version__); print(acl.__file__)"
  python -m palmprint_workbench.tools.verify_assets --strict
  python -m palmprint_workbench.api --host 0.0.0.0 --port 7860
  ```

- A service started without the CANN environment can answer HTTP health checks
  but fail actual NPU inference. Reject such a process rather than adding a CPU
  fallback.
- Restart only the identified service PID. After a restart, verify the listening
  port, `GET /api/health`, `GET /api/bootstrap`, static `/`, and the expected
  process command before interacting with camera hardware.

## Known 310B4 health state and failure policy

- `Health: Alarm` on the established Ascend 310B4 / 8T board is a known board
  condition. Record it in diagnostics, but do not use it alone to block ATC,
  ACL smoke, performance measurement, accuracy evaluation, deployment, or
  runtime compatibility checks.
- Investigate and report concrete failures instead: missing `acl`, failed ACL
  initialization, missing device, nonzero ATC result, missing OM, inference
  mismatch, exit code `139`, device reset, resource leak, camera failure, or
  reproducible test failure.
- Do not fabricate a clean result because the alarm is ignored. Every result
  still needs its own input protocol, warmup/count/repetition parameters,
  artifact hashes, and raw report path.
- Capture the board snapshot with `bash scripts/collect_system_status.sh` before
  a conversion or benchmark campaign. Keep its `npu-smi` output as provenance,
  not as an automatic test gate.

## Debugging runbook

| Symptom | Check | Correct response |
| --- | --- | --- |
| NPU request says PyACL is unavailable | Confirm the launch process sourced CANN; inspect `/api/health` runtime detail | Restart through `run_palmprint_service.sh`; never add a CPU fallback |
| ATC cannot find an operator or exits nonzero | Save the per-model ATC log, input contract, CANN version, and exact command | Mark that precision path failed; do not create a fake OM or substitute a different model |
| Camera preview is slow or wrong-sized | Check V4L2 format, actual frame headers, MJPG/FPS, buffer size, and serial request behavior | Prefer MJPG, validate actual dimensions, downscale only the preview, and release the device |
| Frontend is stale or blank | Check `frontend/dist/index.html`, referenced assets, and `verify_frontend_assets.py --strict` | Rebuild locally, synchronize the bundle, then hard refresh the kiosk/browser |
| API rejects a model | Inspect `/api/bootstrap`, `/api/candidates`, the runtime registry, and reported reasons | Preserve NPU-only execution; fix task, contract, file, SoC, or CANN compatibility rather than adding a quality whitelist |
| Unit test differs locally and on board | Identify missing local dependencies versus a behavior regression | Run the hardware-dependent test in the board conda environment and report both contexts |

For a camera or NPU incident, retain command output, relevant API response,
actual dimensions/format, process PID, and log path. Do not use real biometric
images in screenshots, issue reports, or source control.

## Documentation workflow

- Repository-authored learner documentation, case README files, active sample
  `docs/`, theory chapters, appendices, and slide bodies use Simplified Chinese.
  Keep code, commands, API names, paths, model identifiers, versions, raw log
  excerpts, citations, and upstream quotations in their original language;
  technical English does not justify English prose. Upstream files and raw
  evidence under an explicit archive/evidence allowlist may remain in their
  original language, but the surrounding explanation is Chinese.
- `README.md` is an operating guide only: prerequisites, build, deployment,
  launch, user workflow, and common operational faults. Do not put extensive
  model matrices, hashes, historic logs, or benchmark tables there.
- Numbered documents in a sample `docs/` directory hold detailed engineering
  evidence. Use a two-digit numeric prefix and a descriptive ASCII slug, for
  example `01-architecture.md` or
  `02-device-deployment-and-acceptance-report.md`.
- Keep only the frozen H1/frontmatter number (`第N章：`, `案例 N：`,
  `附录 N：`). H2-H6 headings are semantic and do not repeat `1.`, `1.1`, or
  `4.1`; VuePress and LaTeX generate section numbering. This also applies
  inside sample `docs/`, whose filenames carry reading order.
- Make every heading describe the content directly. Name a table's section for
  the data it contains, not with generic wording such as "results" or
  "migration". Audit headings after a structural rewrite.
- Keep `src/experiment/case4.md` self-contained: it may link to its own images,
  source code, and external sources, but not to other repository documentation.
- Preserve documentation evidence boundaries: state whether a result is a
  conversion check, numerical smoke, recognition metric, performance run, UI
  smoke, or hardware diagnosis. Do not substitute one for another.
- React screenshots must use synthetic ROI and anonymous templates. Keep the
  manifest, image byte count, SHA-256, application hash, viewport, and privacy
  statement together. Validate every image against the manifest before release.
- Markdown under `src/book/`, `src/experiment/`, and `src/appendix/` is the
  source of truth. `latex/chapters/`, `latex/cases/`, `latex/appendices/`, and
  PDFs are generated outputs; never hand-edit them.
- The PDF preface and the practice and appendix reading guides are maintained
  in `latex/manual-preface.tex`, `latex/manual-cases-guide.tex`, and
  `latex/manual-appendices-guide.tex`. `latex/book.tex` includes these files
  directly. The corresponding section READMEs are independent web guides.
- Use `./convert-vuepress.sh` only when the user requests generated LaTeX/PDF
  output. After a requested build, inspect `latex/book.log` and fix source
  Markdown rather than generated LaTeX.

## Verification gates

Run the smallest relevant set first, then broaden it when shared behavior
changes.

| Change area | Required local checks | Required board checks |
| --- | --- | --- |
| Python/API/service | `python -m py_compile`; relevant unit tests | Activated conda test suite, HTTP health/bootstrap, NPU request smoke |
| React frontend | `npm test`; `npm run build`; static bundle verifier | Static root/API load and kiosk/manual touch check |
| Model metadata/export | Manifest/registry tests, hashes, ONNX contract checks | ATC, ACL smoke, numerical comparison, task-specific evaluation |
| Camera path | Unit/API contract tests | V4L2 enumeration, actual resolution/FPS, preview, capture, release |
| Documentation | Link/image/manifest checks, whitespace, `git diff --check` | Verify copied documents and screenshot hashes when deployment is requested |

Useful documentation checks from a sample directory are:

```bash
rg -n "^#|^##|^###" docs README.md
git diff --check
python candidate_manifest.py
```

For performance claims, record the exact model, precision, hardware tier,
dataset/protocol, warmup, timing iterations, repetitions, percentile method,
and report path. Never reuse an old static-model latency as a checkpoint-specific
benchmark.

## Change discipline and handoff

- Use `rg` for search and read relevant code before changing it.
- Preserve a dirty worktree. Never use destructive Git commands or overwrite
  user work without explicit permission.
- Use structured parsers for JSON, manifests, and reports. Validate paths before
  copying, moving, or deleting files.
- Do not submit checkpoints, ONNX, OM, datasets, templates, camera captures,
  or run reports to Git unless the user explicitly requests a small fixture.
- State what was changed, where it was verified, which hardware-only checks
  remain, and any unresolved limitation. Do not claim a board action or metric
  that was not actually executed.
