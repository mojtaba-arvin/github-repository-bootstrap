---

## Invocation and applicability

**Category:** Build, Packaging & External Acceptance.  
**Trigger:** When a deliverable must be a self-contained Docker/OCI image for another host, or CI cannot establish a required external-host acceptance claim.  
**Do not invoke:** Ordinary Dockerfile maintenance, CI-only container tests, or projects with no container deliverable or external-host acceptance requirement.

name: prebuilt-image-external-acceptance
description: Design and validate self-contained, digest-pinned Docker/OCI deliverables and external-host acceptance. Invoke only when an external host or non-CI runtime claim is part of the deliverable.
---

# Prebuilt Image and External-Host Acceptance

## Mission

Turn an experiment that currently depends on a developer workstation or CI runner into a reproducible, source-pinned container that a separate host can execute immediately after `docker pull`.

The expected host experience is:

1. The user has Docker installed and running.
2. The user runs one copy/paste command that fetches a reviewed launcher with `curl`.
3. The launcher authenticates only when needed, pulls one immutable image digest, and starts it.
4. The image starts the experiment directly. It does not install packages, compile code, clone source, build itself, or pull secondary images at runtime.
5. The experiment emits useful live logs, returns a truthful exit code, and publishes a durable evidence bundle to the repository's agreed GitHub location.

The skill is target-agnostic. It is a method, not a preselected Dockerfile, image registry, token scope, platform, release strategy, or test framework. Inspect the target repository's actual build, security, CI, branch, and release contracts before adapting it.

## Non-negotiable invariants

- **Build-time completeness:** every runtime executable, library, test binary, fixture, migration, model, script, CA bundle, and other required resource must be present in the final image. Dependency installation belongs in image build layers, never in the container's normal startup path.
- **No runtime preparation:** after pull, the entrypoint runs the experiment. No `apt install`, `pip install`, `cargo build`, `go install`, `npm install`, source checkout, compiler invocation, or secondary `docker pull` is allowed unless the experiment explicitly tests that behavior and the user has accepted it.
- **Test the deliverable, not only its ingredients:** CI must run the exact final image produced by the Dockerfile and verify its embedded contents. Passing source tests or building an image is insufficient.
- **Immutable identity:** bind source revision, image digest, and base-image digests. Never ask an external user to run a mutable tag such as `:latest`.
- **External-host distinction:** CI validation and external-host acceptance are separate evidence classes. CI success does not prove that the image runs on a separate host.
- **Honest execution:** logs must expose progress and failures without leaking secrets; the process must return nonzero on failure. Do not mask failures with `|| true`, pipelines without `pipefail`, or unconditional success.
- **Evidence durability:** upload a manifest, checksums, logs, and raw experiment evidence to the repository's chosen durable store. Use a GitHub Release asset when the evidence is versioned against a source/image release and the repository's permissions support it.
- **Credential safety:** never put a token in command history, a URL, a Docker CLI argument, logs, image layers, labels, image metadata, or the evidence archive. Never ask a user to paste a token into chat.
- **Portable bootstrap:** do not require the user to manually transfer a script to the host. Prefer a reviewed, commit-pinned `curl | bash` launcher when shell execution is appropriate and the host has Bash. Explain the trust trade-off and provide a checksum/signature verification path when the threat model requires it.
- **No hidden host dependencies:** state the actual host prerequisites and platform limits. Do not claim cross-platform support merely because Docker is available.

## Phase 1 — Reconstruct the actual experiment and target contract

1. Confirm the explicit target repository and experiment/suite. Do not expand to other repositories.
2. Read target-local `AGENTS.md`, README, architecture/acceptance documents, dependency manifests and lockfiles, Docker/Compose files, CI workflows, security policy, release policy, and relevant tests.
3. Inspect the complete history of every relevant Dockerfile, entrypoint, runner, workflow, lockfile, and evidence uploader. Record:
   - the original design and intended execution contract;
   - observed failures and the exact commits that corrected them;
   - whether package installation is in a Docker build layer or runtime startup;
   - whether the workflow actually executes the final image;
   - what external-host evidence has and has not been produced.
4. Separate source-proven facts from user-experience requirements and engineering inferences. Never turn a remembered problem into a historical fact without supporting code, logs, or commit evidence.
5. Identify what the external host must prove that CI cannot: hardware/architecture compatibility, host kernel/runtime behavior, real registry authentication, network access, permissions, filesystem behavior, environment integration, or a separately administered machine. Choose only the claims the test can actually support.
6. Define the experiment's acceptance contract before writing the image: test commands, required services, expected outputs, evidence files, exit semantics, timeout, supported OS/architecture, and external-host completion signal.

### Decision: is external execution necessary?

Use an external host when the acceptance claim depends on an environment or trust boundary not represented by CI, or when the user explicitly requires independent execution outside CI. Examples include a physical device, a customer-like Linux host, a specific CPU/architecture, restricted network, system integration, or validating that a published artifact is usable by someone without the source checkout.

Do not create a second execution stage merely for ceremony. If CI already represents the full target environment and no independent-host claim is required, explain why CI is sufficient. If the external host is required, state the precise additional claim it will establish and the remaining limits.

## Phase 2 — Design the final image as a complete runnable artifact

1. Use a multi-stage build where useful:
   - builder stages contain compilers and build-only dependencies;
   - the final stage contains only runtime dependencies, the runner, precompiled test binaries, fixtures, and required tools.
2. Build all required executables in CI/build stages. For Go, compile test binaries when appropriate. For Rust, select the intended test harness explicitly and copy the correct executable(s); do not rely on a fragile filename glob or the wrong `target/debug/deps` artifact.
3. Include every shared contract/schema/fixture file needed by tests. A successful compile does not prove the final image contains all runtime inputs.
4. Install runtime OS packages in the final image's Dockerfile `RUN` layers. This is build-time installation and is acceptable. Make it explicit in documentation. Do not put package-manager commands in the entrypoint or runtime runner.
5. Embed source identity in OCI labels and a machine-readable source marker. Fail the image build if the expected full source SHA is missing or malformed.
6. Make the entrypoint invoke the experiment directly, preferably with exec-form `ENTRYPOINT` so signals and exit status propagate correctly.
7. Keep state and evidence directories explicit. Define whether evidence is ephemeral inside the container, mounted by the host, or uploaded directly to a remote store.
8. Avoid requiring a host Docker socket. If the experiment needs a database or service, prefer an embedded service, a service process inside the container, or an explicitly documented external endpoint. Mounting the host Docker socket grants powerful host control and must not be a default convenience.
9. Do not put credentials in `ARG`, `ENV` defaults, build args, labels, image history, copied config, or layers. Pass secrets at runtime using the narrowest mechanism compatible with the runner.
10. Document whether the image is single-architecture or multi-platform. Build and test every claimed platform separately.

## Phase 3 — Make startup deterministic and diagnosable

The runtime runner should:

- validate the baked source SHA and supplied immutable image reference;
- validate platform and required configuration before starting expensive work;
- verify that the image corresponds to a successful source-SHA build when the acceptance design requires provenance verification;
- start required local services and wait on readiness probes with bounded timeouts;
- run the actual test/experiment commands, not a placeholder or smoke test presented as full acceptance;
- capture stdout and stderr, command identity, exit code, timestamps, and service logs;
- use explicit timeouts and terminate child processes cleanly on failure or interruption;
- collect failure evidence in a `finally`/cleanup path, including startup failures where possible;
- redact tokens, passwords, authorization headers, private DSNs, and other credentials from command display, subprocess output, exception text, manifests, and uploaded files;
- avoid printing environment dumps or shell tracing with secrets enabled;
- return exit code 0 only for the defined successful outcome and nonzero for every failed or incomplete run.

Test interruption and shutdown behavior. The user should be able to see progress while the experiment runs; do not buffer all output until completion. If subprocess output is captured for evidence, stream a redacted copy to stdout/stderr as it arrives or otherwise provide useful timestamped progress.

## Phase 4 — CI must validate the exact final image

Create or adapt a focused workflow that:

1. Checks out the exact event SHA and verifies `git rev-parse HEAD == GITHUB_SHA`.
2. Runs source-level tests using the repository's locked toolchains and required services.
3. Resolves every upstream base-image tag to a digest and uses those immutable references for both validation and publication.
4. Builds the final image with the source SHA embedded.
5. Executes that exact built image using its real entrypoint. A CI-only mode may skip external-host authentication/evidence publication, but it must not skip the experiment itself.
6. Executes the image's embedded unit/regression tests and checks required binaries, libraries, fixtures, source marker, and entrypoint.
7. Verifies the image can start its required local services without a Docker socket or secondary image pull when that is part of the design.
8. Publishes only after validation succeeds. Do not publish a merely buildable image.
9. Produces an immutable image reference, source-SHA release record/image lock, SBOM, and provenance/attestation where supported.
10. Re-fetches the exact run and checks after completion; report only evidence tied to the exact source SHA.

Do not make the CI-only mode a fake success path. The same final image and actual test commands must execute. Any bypass must be limited to operations that are impossible or inappropriate inside CI, such as a separate-host identity check or external evidence upload.

## Phase 5 — Publish and lock the artifact

Prefer a source-SHA release/tag and a machine-readable lock file containing at least:

- schema version;
- repository/source URL;
- full source commit SHA;
- image name and immutable digest reference;
- base image names and digests;
- build workflow run URL/ID;
- target platform(s);
- publication timestamp where useful;
- SBOM/provenance references or identifiers.

Use the image digest, not a tag, as the external run input. Preserve the lock file as a release asset or another durable versioned artifact.

### Registry visibility and authentication

- Test actual pull permissions from the intended user context.
- Decide deliberately between public and private package visibility.
- Do not assume the workflow's `GITHUB_TOKEN` can change package visibility or administer package settings. If it cannot, retain private visibility and document the authenticated path; do not silently broaden permissions.
- For a private GHCR image, the host needs an account with package access and a token with the minimum required package-read permission.
- Evidence publication may require additional repository-content/release write permission. Separate pull permissions from evidence-upload permissions and document both.
- Never ask the user to paste credentials into chat or put a token literal in a command.
- Prefer a hidden `/dev/tty` prompt when running interactively, or a secure secret manager/environment injection for automation. Check for empty input before invoking `docker login`.
- Authenticate with `docker login --password-stdin`; do not rely on an interactive Docker prompt.
- Be aware that Docker container environment variables may be inspectable by privileged host users. Use a trusted host and state this boundary.

## Phase 6 — Build a safe one-command host launcher

The user should not need to create a file, copy a script over SSH, clone the repository, install a language runtime, or install dependencies. A typical interface is:

```bash
IMAGE_REF='ghcr.io/OWNER/IMAGE@sha256:FULL_DIGEST'
curl -fsSL 'https://raw.githubusercontent.com/OWNER/REPO/REVIEWED_COMMIT/path/to/launcher.sh' |
  bash -s -- "$IMAGE_REF"
```

This is an interface example, not a command to copy with placeholders. Generate the final command from verified repository, commit, launcher path, image digest, and target host requirements.

### Launcher invocation contract — mandatory end-to-end check

A launcher that requires an immutable image reference as a positional argument must receive that argument in **every** documented and generated invocation. Downloading the script and executing it later does not implicitly preserve shell variables or arguments.

Before handing a command to the user:

1. Inspect the launcher's actual argument parser and derive its exact invocation contract (required positional arguments, flags, and environment variables). Do not infer the interface from its filename, README prose, or a previous version.
2. Choose one supported delivery form and make the command match it exactly:
   - **Piped execution:** `curl ... | bash -s -- "$IMAGE_REF"` (the `--` separates Bash options from script arguments).
   - **Downloaded script:** `curl ... -o launcher.sh`, then `chmod +x launcher.sh`, then `./launcher.sh "$IMAGE_REF"`.
   Never show `./launcher.sh` without the required digest argument when the script expects `$1`.
3. Define `IMAGE_REF` in the same copy/paste block before using it, or pass the complete verified digest literal directly. Do not rely on an earlier assistant message, terminal session, shell tab, or unstated environment variable.
4. Generate the command only after verifying the exact published digest and the reviewed launcher commit/path. Do not substitute a tag, a digest from another build, or an example placeholder.
5. Keep line continuations syntactically valid: a backslash must be the final character on its line. Do not include Markdown link brackets or angle-bracket URL wrappers inside shell commands.
6. Make the launcher's missing/extra-argument error actionable (state the required argument format) and ensure argument validation happens before Docker login, network pulls, or other side effects.
7. Test the **user-facing command itself**, not just the script body: use a mocked Docker executable or a shell integration test to prove the exact digest reaches the pull and run operations. Also prove that omitting the digest exits nonzero before Docker is called, and that mutable tags are rejected.
8. If the launcher is downloaded to a file, test that invocation form independently. If both piped and downloaded forms are documented, test both. The final handoff must contain one complete copy/paste block for the selected form.

Do not tell the user to run a download/chmod/execute sequence unless the final execute command includes every required argument. This is a release-blocking handoff defect: a valid launcher with an incomplete invocation is not an operational acceptance workflow.

### Pull failure behavior

A registry transfer failure such as `unexpected EOF` occurs during image pull, before the container starts. Report it as a pull-stage failure, not as an experiment or benchmark failure. Where appropriate, implement a small bounded retry policy with capped backoff for transient pull failures; preserve and return the final Docker exit code, never run the container after an unsuccessful pull, and emit best-effort diagnostics such as Docker disk usage and host free space. Do not retry indefinitely or claim the cause is known from `unexpected EOF` alone. Distinguish authentication/permission errors from transient transport failures when the available output permits it.

The launcher must:

1. use a strict, portable Bash subset supported by the declared host; avoid GNU-only assumptions when macOS/BSD hosts are in scope;
2. validate argument count, registry, image name, and a full `sha256` digest; reject mutable tags;
3. validate platform and environment-variable names before network operations;
4. check Docker CLI and daemon readiness before prompting for credentials;
5. read hidden credentials from `/dev/tty` when needed, check read status and reject empty input;
6. never use `exit` in a fragment intended to be sourced into an interactive user's shell. Prefer a standalone script process so failures cannot terminate the user's SSH shell;
7. use `docker login --password-stdin`, then pull the exact digest and run it;
8. pass only documented runtime variables and the exact image reference;
9. install an EXIT trap that logs out and removes local secret variables even when pull/run fails;
10. preserve the container's exit status and display a clear final result;
11. avoid writing credentials to temporary files unless the file is private, short-lived, reliably removed, and required by the interface;
12. support non-interactive execution only when credentials are securely injected; do not attempt an interactive Docker login when stdin is not a terminal;
13. avoid shell features or control flow that leave SSH sessions stuck, backgrounded, or unexpectedly closed.

Test the launcher with a mocked Docker executable. Verify success and failure paths: empty token, no TTY, login failure, pull failure, run failure, logout, cleanup, exact digest propagation, token absent from CLI arguments/logs, mutable tag rejection, and correct exit status. Test the actual script with `bash -n` and the target's shell compatibility checks. A mock test does not replace a real image run.

A `curl | bash` command executes remote code. Pin the URL to a reviewed commit SHA; do not use a moving branch URL for reproducible instructions. For higher-assurance environments, download to a temporary file, verify a published checksum/signature, then execute it. Explain this trade-off plainly.

## Phase 7 — Design external-host evidence publication

The external runner should create a uniquely named evidence bundle tied to the source SHA, image digest, build run, and external run ID. Include, as applicable:

- status: completed/failed/incomplete;
- exact source SHA and image digest;
- build workflow run ID and URL;
- external run ID and UTC timestamps;
- host OS/kernel/architecture/runtime metadata (only non-sensitive fields);
- executed command/test identifiers and exit codes;
- stdout/stderr and service logs;
- raw test traces/results;
- checksums (for example SHA-256) for every payload file;
- a manifest describing every file and its digest;
- a concise summary and known limitations.

Upload evidence to a durable, discoverable location:
- GitHub Release asset for a source/image/run-specific acceptance record;
- workflow artifact when the evidence is tied to CI and its retention period is appropriate;
- another explicitly approved durable store if required by the target.

For GitHub Release publication:
1. create a unique release tag that cannot collide with another run;
2. set the target commit to the verified source SHA;
3. upload a compressed archive as a release asset;
4. verify GitHub reports the asset as uploaded and its size matches the bytes sent;
5. print the release/asset URL and include it in the final logs;
6. never put the token in the archive or release notes.

Do not upload only a green badge or summary if raw logs/traces are needed to reproduce or investigate the result. Preserve failure evidence too. Do not label an external run successful until upload and verification succeed. If tests pass but publication fails, report that distinction and return nonzero or a clearly separate publication-failure state.

## Phase 8 — Separate CI validation from external-host acceptance

Track these as separate states:

- `SOURCE_TESTS_PASS`: source-level suites passed.
- `IMAGE_BUILD_PASS`: image built from the exact source SHA.
- `IMAGE_RUNTIME_CI_PASS`: the exact final image ran the actual experiment successfully inside CI.
- `IMAGE_PUBLICATION_PASS`: digest, lock file, SBOM/provenance were published and verified.
- `EXTERNAL_HOST_RUN_PASS`: a separate host ran the exact published digest and the experiment passed.
- `EVIDENCE_PUBLICATION_PASS`: external evidence was uploaded and verified at the required durable location.

Overall physical/external acceptance requires all states that the target contract marks mandatory. A successful CI run is never proof of external-host acceptance. A successful experiment with failed evidence upload is not a complete evidence-published acceptance.

## Phase 9 — Operational verification and failure analysis

Before declaring completion, verify:

- exact source SHA and image digest;
- base image digests and image lock;
- workflow run(s) on the exact source SHA;
- final image's real entrypoint was executed in CI;
- embedded tools and test artifacts are present;
- external host platform matches the image's declared support;
- registry authentication and image pull succeeded;
- no runtime package installation/build/checkout/secondary pull occurred;
- logs are visible and useful;
- failure exit status is nonzero and success status is zero;
- cleanup and signal handling are correct;
- evidence manifest/checksums are valid;
- Release asset is uploaded and retrievable;
- secrets/DSNs are absent from logs and archive;
- limitations and any unverified dimensions are explicit.

When a failure occurs, identify the stage precisely: launcher input, authentication, pull, container startup, service readiness, experiment/test, evidence packaging, GitHub API upload, or post-upload verification. Do not ask the user to debug a failure that can be reproduced in CI or with a mocked launcher. Repair the code/CI path first, then provide one complete command.

## Phase 10 — Report and handoff

Report in this order:

1. user-visible host experience and exact one-command invocation;
2. what the image does immediately after startup;
3. what the user must have installed/configured on the host;
4. exact source SHA, image digest, platform, and build workflow evidence;
5. separate CI and external-host acceptance states;
6. evidence Release/asset URL and manifest/checksum location;
7. known limitations and any unverified claims.

Never say "works on any machine" when only one OS/architecture was tested. Never say "no dependencies" when Docker, network access, registry access, or a GitHub token is required. Prefer "no project packages or build tools need to be installed on the host" when that is the precise claim.

## Reusable acceptance plan

Before implementation, copy and complete [ACCEPTANCE-PLAN-TEMPLATE.md](./ACCEPTANCE-PLAN-TEMPLATE.md). Keep it in the target repository or the relevant Issue/PR as appropriate. Do not copy private prompts or orchestration into a public target repository; publish only target-specific technical documentation.

## E-002 reference case: verified decisions and lessons

This section records a worked example from `mojtaba-arvin/agent-native`. It is not a universal template and must be rechecked against live source before reuse.

### Original artifact and execution design

- `experiments/e002/lifecycle-acceptance/Dockerfile` was introduced in commit `7b1a98082c6c` (2026-12-05). It used Go and Rust build stages, then a PostgreSQL final stage. Go test code and a Rust test executable were copied into the final image. The final image installed its runtime OS tools in Dockerfile build layers and used a Python runner as its ENTRYPOINT.
- The original workflow was introduced in `67ee7bdfdfd1`. It checked out the exact source SHA, ran source tests, built the image, executed the final image in CI, verified that required binaries/tools existed, then published the image after validation.
- Therefore, the inspected Dockerfile history does **not** establish that the E-002 container installed packages after `docker pull`. The verified fact is that packages were installed while building the image. The no-runtime-install requirement is the correct user-experience contract and must be kept explicit.

### Build and test artifact corrections

The initial implementation needed several real build fixes:

- `ff70bab60547`: corrected output-directory creation and executable checks for installed CLI tools.
- `30ebe5f1fd6d`: copied the full E-002 tree into the Rust build stage so shared contract files were available, rather than copying only the Rust subdirectory.
- `8dd9e53a75ef`: corrected recursive discovery of Cargo test executables.
- `0224238bbaa5`: restricted compilation to the canonical Rust library test harness with `cargo test --locked --no-run --lib`, avoiding ambiguity from multiple Cargo harnesses.
- `158722d388d6`: added a PostgreSQL service to the source-level CI job so the Go/Rust suites could run against their required database.
- `a1ee5738909d`: added the packaged runner's unit tests to the final-image verification step.

These fixes demonstrate why "Docker build succeeded" is not a sufficient acceptance criterion: the final image must contain the right executable test harness and every shared input required at runtime.

### Exact-image and provenance hardening

- `5278e269a250` and `f62ca1d9deaf`: resolved all upstream base image tags to immutable digests in both validation and publication, and recorded the base digests in `image-lock.json`.
- `b4d0a8c8783e`: fixed parsing of multiline Buildx inspect output so the resolved digest was extracted correctly.
- The workflow ran the final image in CI and verified the entrypoint, Go binary, Rust test binary, Python, PostgreSQL client, GitHub CLI, Docker CLI, source marker, and runner unit tests.
- The image was published with SBOM/provenance and an artifact attestation. A source-SHA release carried `image-lock.json`, including the immutable image reference and build run URL.

### Registry and evidence-publication decisions

- `ea387d5e2cae` attempted to make the GHCR package public through the workflow token. That package-visibility operation was not supported by the available token permissions.
- `dc31095b1009` removed the unsuccessful visibility mutation. The package remained private; the physical host therefore needed explicit GHCR authentication and package access.
- `60cdbbfc44b4` corrected the release-asset upload path/content-type handling in the runner.
- The runner validates its baked source SHA and immutable image reference, looks up a successful image workflow for that exact SHA, verifies the OCI attestation, starts PostgreSQL embedded in the container, runs precompiled Go and Rust lifecycle tests, checks semantic trace parity, creates checksums and a manifest, and uploads a uniquely named evidence archive as a GitHub Release asset.
- `0e70714fd409`, `265cced078c0`, `834283267ceb`: centralized and corrected redaction of tokens, passwords, and PostgreSQL DSNs in logs/output.

### Host invocation and SSH-shell failure

The README initially documented a hand-written command fragment that read a token, piped it to `docker login`, pulled the image, ran it, logged out, and unset the token. This was not a reusable launcher and depended on the token being read successfully in the same shell.

When the user ran a fragment that assumed `GH_TOKEN` was already populated, Docker received empty stdin and reported that it could not perform an interactive login without a TTY. The fragment then used `exit 1`, which could terminate the interactive SSH shell. The correction was not to ask the user to copy a script file manually: it was to create a reusable standalone launcher that:
- prompts securely through `/dev/tty` if credentials are not supplied;
- checks for empty input before Docker login;
- uses `--password-stdin`;
- rejects mutable image tags;
- pulls and runs the immutable digest;
- logs out and clears token variables in an EXIT trap;
- runs as a separate Bash process so its failure does not execute `exit` in the user's parent shell.

The launcher was added at `scripts/physical-acceptance/run-ghcr-acceptance.sh` and is served from a commit-pinned raw GitHub URL. The user executes it through `curl -fsSL ... | bash -s -- "$IMAGE_REF"`; no local clone or manual script transfer is needed. A mocked-Docker test and Python test adapter were added in PR #680, merged as `910fbd40351134627aa3d671204bad6192741067`.

### Why the external host mattered

CI proved that the exact final image could start and execute the lifecycle experiment in the GitHub Actions runner. The external run was still necessary to prove the published artifact could be pulled and run from a separate Linux host with the user's Docker/registry/network context, that the runner could verify its build attestation outside the CI job, and that real external evidence could be uploaded to the correct GitHub Release location.

The E-002 image is explicitly Linux amd64. This does not prove macOS-native or ARM64 execution. Docker Desktop may provide a Linux VM on a Mac, but that is a different host/runtime path and must be tested separately if it is part of the support claim.

### Reusable lesson

A deliverable image is not "a Dockerfile that builds." It is a published, immutable, self-contained executable artifact whose final runtime was exercised in CI, whose external invocation is one command, whose failures are observable, and whose independent-host evidence is durable and verifiable.


## Phase 9A — Diagnose registry blob delivery from the external host

A successful `docker login` and an HTTP response from `https://ghcr.io/v2/` prove neither that image layers can be downloaded nor that the registry's redirected blob/CDN path is reachable. Treat registry control-plane access and layer data-plane delivery as separate paths.

### Evidence model

For every pull failure, record the exact stage and distinguish:

- DNS resolution of `ghcr.io` from DNS resolution of each blob redirect/CDN hostname;
- TCP connection, TLS handshake, first-byte latency, transfer duration, HTTP status, bytes received, and curl/Docker exit status;
- IPv4 versus IPv6 behavior where both are available;
- registry authentication/authorization from transport failures after authorization;
- Docker daemon storage exhaustion, inode exhaustion, filesystem quota, daemon restart, and network interruption;
- a failure before any bytes arrive from a transfer that starts and then truncates.

Do not infer that the user's general internet connection is weak from `unexpected EOF`. It only establishes that the response/stream ended before the client received a complete object. A fast `ghcr.io/v2/` probe is not a blob-path test.

### Safe diagnostic sequence

1. **Capture host and daemon facts before changing anything.** Record OS/release, architecture, Docker client/server versions, daemon operating system, storage driver/root, available bytes and inodes for the Docker data root, Docker storage usage, configured HTTP(S) proxy presence (boolean only), and whether a VPN/proxy is in use only when the user explicitly supplies that fact. Never dump the environment or print proxy URLs, credentials, Docker config, or daemon configuration containing secrets.
2. **Resolve the registry endpoint.** Record A/AAAA answers and resolver errors for `ghcr.io`; probe TCP/TLS and HTTP response timing. Treat an unauthenticated 401 from `/v2/` as an expected authentication challenge, not as a failure.
3. **Obtain the exact manifest and layer metadata using the same authorized package identity as the pull.** Resolve the immutable image digest to its platform-specific manifest and record media type, config digest, layer digests, and compressed sizes. Do not assume a manifest-list digest is itself a layer manifest. Compare the target platform manifest with the launcher platform.
4. **Discover the real blob data path.** For a selected layer, issue an authenticated Registry API blob request and follow its redirect without printing or persisting signed redirect URLs in ordinary logs. Capture only the redirect hostname, resolved IP, HTTP status, timing, bytes received, and transfer result. If response headers or redirect URLs must be retained for diagnosis, place them in a mode-0600 temporary file, redact the full `Location` value before display, and reliably remove the file.
5. **Probe the redirected host independently.** Resolve the blob/CDN hostname and measure TCP/TLS/HTTP behavior. Test IPv4 and IPv6 separately when supported. A registry endpoint probe alone must never be reported as proof of CDN reachability.
6. **Run a bounded, low-impact transfer test.** Prefer a small byte range from a representative layer or a bounded sample; verify the returned `Content-Range`, status, and byte count. If a full transfer is necessary to reproduce the fault, make it opt-in, explain its bandwidth/disk cost, stream to a disposable file, enforce a strict size/time limit, and delete it afterward. Do not repeatedly download hundreds of megabytes merely to collect diagnostics.
7. **Correlate with Docker's actual pull.** Record each attempt's elapsed time, layer progress, final Docker error, and daemon events/logs when the host permits access. If daemon logs are inaccessible, say so; do not imply that client output contains daemon-side root cause.
8. **Compare the same immutable digest from a second network only when available and authorized.** A successful pull elsewhere narrows the issue to a host/network/path difference but does not, by itself, prove which component is faulty. Never route credentials through an untrusted diagnostic relay.
9. **Produce a redacted diagnostic report.** Include a stage timeline, hostname-level DNS/TLS/transfer measurements, platform manifest and layer metadata, storage facts, retries, and a cautious conclusion with confidence. Exclude tokens, authorization headers, signed query strings, cookies, private IPs where sensitive, and raw environment/config dumps.

### Credential and privacy rules for blob probes

- Never place PATs, bearer tokens, Docker credentials, or signed blob URLs in command-line arguments, logs, artifacts, issue comments, telemetry, or chat.
- Do not use shell tracing (`set -x`) around authentication or signed URLs.
- Prefer a short-lived in-memory credential exchange or a private mode-0600 curl config/header file with a cleanup trap; ensure diagnostics never print that file.
- Do not use `curl -v`, `--trace`, or verbose HTTP debug output in a user-facing log unless the output is captured privately and scrubbed before any display or upload.
- Keep diagnostic probes read-only. Do not alter DNS, firewall, MTU, proxy, Docker daemon, or host network settings automatically.
- Ask for user approval before any bandwidth-heavy full-layer test or any change to a user's network configuration.
- If the package is private, use only the existing narrowly scoped package-read credential. Do not make a package public to simplify diagnosis.

### Interpret results without overclaiming

- Registry DNS/TLS succeeds but blob-host DNS fails: likely resolver/filtering issue on the redirected data path; capture the hostname and resolver error, then recommend a narrowly scoped DNS/network remedy rather than changing the whole host.
- Registry succeeds but blob-host TCP/TLS times out or resets: likely network path, proxy, firewall, VPN, or CDN edge reachability; compare address families and a second trusted network before attributing blame.
- Blob host connects and starts transferring but bytes stop early: likely interrupted data transfer or intermediary timeout/reset; compare repeated bounded measurements and daemon logs.
- Blob transfer completes and checksum matches but Docker fails: investigate Docker daemon storage, extraction/unpacking, filesystem quota/inodes, daemon restarts, and architecture/manifest selection.
- `no space left on device`, quota, or inode exhaustion: classify as local storage, not internet.
- 401/403 or denied responses: investigate package visibility, account access, token scope/expiry, and exact repository/package identity; do not classify as a network interruption.
- Different IPv4/IPv6 outcomes: report the measured difference. Do not globally disable an address family automatically.
- All direct probes pass but Docker still fails: preserve Docker and daemon evidence; the probe may not reproduce Docker's concurrent/ranged transfer behavior or its proxy configuration.

The final diagnosis must state what was observed, what remains unproven, and the next least-invasive discriminating test. Never present a likely cause as confirmed without a reproducible measurement.

## Phase 9B — Reduce image transfer size without weakening the artifact

Image size is an operational reliability concern: fewer compressed bytes reduce transfer time and the window in which an unstable connection can interrupt a pull. Optimize only after recording a baseline for the exact published platform digest.

### Measure before editing

1. Record total compressed image size from the platform manifest and the size of every compressed layer. Keep manifest-list/index size separate from platform image size.
2. Record uncompressed layer sizes and image history where available; identify which Dockerfile instruction created each large layer. Remember that deleting a file in a later layer does not remove its bytes from an earlier layer.
3. Inventory final-image contents by purpose: runtime libraries, Python/site-packages or other dependencies, native shared libraries, models/data, benchmark fixtures, caches, compilers, package managers, documentation, tests, and build intermediates.
4. Distinguish files required by the external experiment from files merely present in the build context. Never remove fixtures, test binaries, CA certificates, shared libraries, or metadata required by the real entrypoint.
5. Save a reproducible before-measurement tied to source SHA, Dockerfile, platform, base-image digests, and image digest.

### Safe optimization order

1. **Build context:** use a reviewed `.dockerignore` to exclude VCS history, local virtual environments, caches, generated reports, local evidence, credentials, and unrelated datasets. Verify that every required source/fixture remains included.
2. **Multi-stage boundary:** keep compilers, headers, package build tools, test-only build dependencies, and intermediate artifacts in builder stages. Copy only runtime executables, runtime libraries, required metadata, and the explicit experiment assets into the final stage.
3. **Runtime dependency closure:** derive the actual runtime dependency set from the final entrypoint and test suite. Remove build/test extras only when the experiment does not import or execute them at runtime. Validate imports and dynamic shared-library resolution inside the final image.
4. **Base image:** compare supported slim/minimal bases using the same pinned digest policy. A smaller base is acceptable only if CA certificates, timezone/data needs, libc compatibility, native libraries, security updates, and all real tests remain correct.
5. **Package-manager residue:** install runtime OS packages in build layers and remove package indexes/cache in the same layer. Do not install packages after pull. Do not delete files in a later layer and claim the earlier layer became smaller.
6. **Python and other language artifacts:** use locked, reproducible runtime dependency sets; avoid copying caches, bytecode where not useful, editable installs, test-only extras, and duplicate package metadata. Do not replace locked dependencies with unpinned versions just to reduce bytes.
7. **Layer design:** combine cleanup with the install instruction that creates the removable files; order stable dependency layers before frequently changing source layers. Layer reordering can improve cache reuse but does not by itself reduce the bytes a fresh host must download.
8. **Compression and publication:** use a supported OCI compression format/level consistently across validation and publication. Measure the actual compressed layer bytes for the target runtime; do not assume a different compressor is smaller or universally compatible.
9. **Optional assets:** move large optional datasets/models out of the default image only if the experiment contract can operate without runtime downloads. If an asset is mandatory, bake it in or publish it as a separately digest-pinned artifact with an explicitly accepted fetch stage; never silently add a secondary pull/download.
10. **Architecture:** publish only the platform(s) actually built and tested. Do not claim multi-architecture support or add emulation as a shortcut to image-size optimization.

### Release gates after optimization

- Build the image from the exact source SHA and pinned base digests.
- Execute the exact final image and its real entrypoint in CI; run all embedded and integration tests.
- Verify required binaries, Python imports/native libraries, CA trust, fixtures, source marker, image lock, SBOM, provenance, and evidence uploader.
- Compare before/after compressed bytes per platform and per layer; report absolute and percentage change. Do not use uncompressed virtual size as a substitute for network transfer size.
- Pull the exact optimized digest from a clean Docker cache and execute it; an already cached image is not a valid pull-size or transfer test.
- Verify external-host launcher compatibility and evidence publication after the new digest is published.
- Preserve the prior known-good digest until the optimized digest passes all required gates. Never overwrite or mutate an immutable artifact.
- If a smaller image requires weaker tests, omitted runtime assets, mutable dependencies, a public package visibility change, or a new unapproved runtime download, reject that optimization.

### Required output for an image-transfer incident

The incident report and follow-up PR must include:
- the failed stage and exact observed Docker error;
- whether registry and blob/CDN paths were separately tested;
- DNS/TLS/transfer observations for each relevant hostname and address family;
- Docker storage/daemon findings;
- exact image digest, platform manifest, and largest compressed layers;
- measured before/after compressed image size;
- what was changed and why it preserves the experiment contract;
- exact-SHA CI evidence and a clean-cache pull result;
- what still requires the user's external host.

Do not close external acceptance based on a successful diagnostic probe or a smaller image. Only the exact external run and its required durable evidence can satisfy external-host acceptance.

## Consumer customization

Before applying this Skill to a target repository, check for `agent-customizations/skills/prebuilt-image-external-acceptance.md` at that target's repository root. If it exists, read it as an additive, target-specific extension. The canonical Bootstrap Skill remains the base contract. The extension may add product context, narrow scope, name local paths or commands, specify implementation preferences, and add acceptance criteria. It must not weaken canonical safety, privacy, security, authorization, evidence integrity, or target-local governance. On conflict, preserve the stronger control and report the conflict; do not edit the canonical Skill copy. Change this reusable procedure through a reviewed Bootstrap change; customize one consumer through its repository-owned extension file. Never put secrets in the extension.
