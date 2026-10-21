# Overlord

Minimal per-workspace dev container launcher + standalone VM setup.

- **Container**: `overlord` runs agents in a per-workspace container, exposing the launched folder and its `.overlord/` state rather than your host home or sibling projects.
- **VM direct**: `setup.sh` installs the same tools on **Debian 13 or Ubuntu 22.04/24.04/26.04 LTS**, configuring one explicitly selected account.

Includes zsh + oh-my-zsh, zellij, LazyVim, Node 24, uv, AWS CLI, CodeGraph, Prime Agent and Claude Code. Oh My Pi (OMP), DeepSeek Harness, and Codex CLI are no longer installed or integrated. Setup removes only the Codex distribution it installed itself; it does not uninstall other copies or delete host-saved data such as `~/.codex`. See the container migration notes before recreating old containers.

## Quick start (container)

Requires host **Python >=3.12** and **rootless Podman** (native Linux or a locally managed **Podman Machine on macOS**), or rootful Docker/Docker Desktop with a local Unix-socket context. Run the launcher as a non-root host user. Arbitrary remote servers and rootless/userns-remapped Docker are unsupported. Help and argument errors do not require an engine. The container image uses Debian 13; native VM support is listed below. Ubuntu 22.04's system Python is sufficient for native setup but not for the container launcher, which still requires Python >=3.12.

```bash
git clone https://github.com/irisphera/overlord.git
cd overlord
mkdir -p "$HOME/.local/bin"
ln -s "$(pwd)/scripts/overlord" "$HOME/.local/bin/overlord"
export PATH="$HOME/.local/bin:$PATH"

cd /path/to/project
overlord          # creates container, runs setup.sh, opens shell
```

On macOS, start your existing VM with `podman machine start`; use `podman machine init --now` only if you have not created one. Use its rootless connection from `podman system connection list`. Overlord supports the default connection, `CONTAINER_CONNECTION`, and `CONTAINER_HOST`, following Podman's selection precedence. The workspace must be shared into the VM at the same path; [Podman Machine shares the host home by default](https://docs.podman.io/en/latest/markdown/podman-machine-init.1.html#volume-v-source-target-options). A VM share does **not** expose that entire share inside the agent container: Overlord mounts only the selected workspace and its state.

## Everyday commands

```bash
overlord                 # open shell (default)
overlord shell
overlord zellij
overlord fresh           # remove container (keep image + .overlord)
overlord purge           # remove container + image
overlord help
```

First run builds the image, starts the container, waits for entrypoint readiness, then runs workspace setup and runtime configuration. Initialization is marked complete only after success; a failed initialization is retried on the next launch. Later runs reuse the initialized container, including after stop/start. Lifecycle mutations are serialized per canonical workspace path. `fresh`/`purge` retain `.overlord/` state.

Setup failures report the exit status and both stdout and stderr. Fix the failing workspace script, then run `overlord` again; a purge is not required to retry initialization.

## Direct VM setup

Supported systems: **Debian 13 (trixie)** and **Ubuntu 22.04, 24.04, or 26.04 LTS**, on **x86_64 or arm64**, with their standard apt repositories (including Ubuntu universe). Tool installation requires root or existing non-interactive sudo; the installer does not grant privileges or edit VM sudoers.

```bash
git clone https://github.com/irisphera/overlord.git
cd overlord
bash setup.sh                    # current non-root account; needs sudo -n
sudo bash setup.sh --user alice  # existing account and real home directory

# Standalone delivery; no checkout or adjacent files required:
curl -fsSL https://raw.githubusercontent.com/irisphera/overlord/main/setup.sh | bash -s -- --user alice
```

The target defaults to `SUDO_USER`, then the invoking non-root account. Root must pass `--user NAME` if `SUDO_USER` is absent. System tools are installed in root-owned `/opt/overlord` distributions and published through `/usr/local/bin`; their installers and version probes use root's environment, not the target's agent directories. Shell, editor, skills, and agent configuration run as the target account. Other users' homes are not configured or copied. Existing nvm installations are left alone; Overlord's Node 24 takes precedence through its managed PATH block.

npm global installs default to `/usr/local`, keeping workspace-installed executables on PATH across Node upgrades. Explicit npm prefix settings still take precedence; project-local installs stay in the project.

Python environments use **Astral uv**; Conda is not installed or required. The installer uses `/usr/bin/python3` for configuration edits, independently of any activated Python environment. Neovim is installed from a checksum-verified, pinned upstream release because older distro packages do not meet [LazyVim's runtime requirements](https://www.lazyvim.org/).

Version precedence: explicit environment variables, then `--versions FILE` or adjacent `config/tool-versions.env`, then embedded standalone defaults. The manifest is parsed as data, not sourced as shell. It pins Node, Neovim (`NVIM_VERSION`), zellij, CodeGraph, and Prime Agent. `CLAUDE_CODE_VERSION` alone may name an npm dist-tag (default `next`) instead of a version; see Claude Code below. Required downloads, installs, and executable version checks fail setup; optional skill downloads and LazyVim plugin synchronization report warnings.

Use `--profile native` (default) for VMs. `--profile container` additionally enables Runpod Docs MCP for Prime. The thin `setup-devcontainer.sh` adapter selects the container profile and `overlord` account; it propagates failures from the shared installer.

### Language servers

Setup installs TypeScript/JavaScript, Python (Pyright), PHP (Intelephense), Java (JDTLS), HTML/CSS/JSON, Bash, YAML, and Markdown (Marksman) servers. npm server versions are pinned in `config/tool-versions.env`; JDTLS, its dedicated Java runtime, and Marksman use checksum-pinned upstream releases. TypeScript 6 stays beside its language server because TypeScript 7 no longer includes `tsserver.js`. The dedicated Java runtime does not change the application's Java installation. JDTLS uses separate writable caches per user/project and picks up Octopus's `/opt/lombok.jar` when present.

Repository `setup-devcontainer.sh` files install their additional tooling and repair incompatible or inaccessible server installations. They reuse valid `/opt/overlord` distributions and use `/usr/local` for fallback npm installs instead of a user's nvm prefix.

### Claude Code

Setup installs Claude Code with npm from `@anthropic-ai/claude-code@next`. `CLAUDE_CODE_VERSION` defaults to the `next` dist-tag. Setup resolves the tag to the version it currently points at, installs that version as a root-owned distribution in `/opt/overlord/claude-<version>`, verifies `claude --version`, and publishes `/usr/local/bin/claude`. Set `CLAUDE_CODE_VERSION` to a version (for example `2.1.281`) to pin it. When [Safe Chain](https://github.com/AikidoSec/safe-chain) is on `PATH`, the install passes `--safe-chain-skip-minimum-package-age`, because a fresh `next` release is younger than Safe Chain's minimum package age. Plain npm would only warn about the unknown flag, so it is omitted there.

The distribution is root-owned, so the managed shell block sets `DISABLE_AUTOUPDATER=1`. Update Claude Code by re-running setup, or with `overlord purge` then `overlord` for containers. In containers, Claude Code's login, settings, and sessions persist in the workspace's `.overlord/claude-data` (see Container details).

### Prime Agent model policy

| Agent / work | Model | Reasoning effort |
| --- | --- | --- |
| Prime Agent — default | `deepseek-flash` on `opencode-go` | selected level; `off` → `none` |

- **Prime Agent models:** setup manages five `opencode-go` models — `deepseek-flash` (the default), `muse-spark-1.3-contributor`, `mimo-v2.6-flash`, `mimo-v2.6-pro`, and `space-bunny-free` — plus `gemini-3.8-flash` on `google-vertex`. It manages no Azure (`azure-openai-responses`) or GPT model for Prime. Re-runs and container starts remove the previously managed `gpt-5.6-sol`, `gpt-5.6-luna`, `grok-4.6`, `gpt-6-astra`, and `union-alpha` entries (and the retired `deepseek-v4.1-flash`) but keep models you added to those providers; a provider left empty is removed because Prime rejects it. Setup re-runs also move a default model that pointed at a removed entry to DeepSeek Flash and drop removed entries from the recent-model list. Any other selection, including every managed model, stays selected.
- **Prime built-ins:** `models.json` can add and override models but cannot hide Prime's own catalog. Prime's built-in `opencode-go` models, including `gpt-5.6-luna` and `grok-4.6`, stay listed whenever `OPENCODE_API_KEY` is set. Its Azure models appear only when `AZURE_OPENAI_API_KEY` is set; the launcher forwards no API key variables into containers. They keep their native windows, so the 150k policy below does not apply to them.
- **Compaction threshold:** every managed Prime model auto-compacts at 150,000 tokens. Prime compacts when `contextTokens > contextWindow - reserveTokens` and `reserveTokens` defaults to 16,384, so setup writes a `contextWindow` of 166,384 for all of them and the model name carries the threshold, not the provider window (`DeepSeek Flash (150k)`). A model's larger real window is deliberately unused; raising the threshold means raising it here. Setting `reserveTokens` in `settings.json` moves the threshold away from 150k. Older setups also wrote a 256k `"*"` override; Prime ignores that ID, and setup now removes it.
- **Output tokens:** Prime 0.9.5 sends `min(maxTokens, 32000)` as every request's output cap, and a custom model without `maxTokens` defaults to 16,384. `models.json` cannot remove the cap (`maxTokens` must be positive), so every managed model carries `maxTokens: 32000`, Prime's own ceiling, and imposes no lower limit of its own.
- **Space Bunny:** the Zen gateway lists the model only as `space-bunny-free` (there is no `space-bunny` ID). The entry pins the OpenAI Chat Completions route (`openai-completions`, `https://opencode.ai/zen/go/v1`) with image input. The gateway accepts `minimal` through `max` but rejects `none` with HTTP 400 (probed 2026-09-23), and Prime sends `none` for `off`; the `thinkingLevelMap` therefore disables `off`, so a saved `off` is clamped to `minimal`, and maps `xhigh` and `max` explicitly so Prime offers them.
- **MiMo V2.6:** Setup adds `mimo-v2.6-flash` and `mimo-v2.6-pro` on `opencode-go` with image input. The Zen gateway serves both only over the OpenAI Chat Completions route, so the entries pin `openai-completions` and `https://opencode.ai/zen/go/v1` (`/responses` and `/messages` answer 503; probed 2026-09-22). Their `thinkingLevelMap` disables the gateway-rejected `minimal`, `xhigh`, and `max` selectors, so a saved level above `high` is clamped to `high`.

- **Muse Spark:** the gateway accepts `minimal` through `max` and rejects `none`. Compaction requests no effort, and Prime's Responses route then sends the map's `off` value, which defaults to `none`. The managed entry replaces Prime's built-in one, so it writes the whole `thinkingLevelMap` with `off` mapped to `null` and restates the built-in image input and the `openai-responses` route. Without the route, Prime sends Chat Completions requests, which the gateway refuses with `400 Model does not support this protocol`.
- **Prime without overlord:** `scripts/prime-models` applies the same policy to any `models.json`, by default `~/.prime/agent/models.json`, for example on macOS, where setup does not run. It runs the policy code from the adjacent `setup.sh`, merges like setup does, and saves `models.json.bak` before its first change. Run `prime-agent shutdown` afterwards so new sessions load the file. `.overlord/prime-agent-data/models.json` is this repository's workspace copy, and a test fails when it falls behind the policy.

```bash
python3 /path/to/overlord/scripts/prime-models            # ~/.prime/agent/models.json
python3 /path/to/overlord/scripts/prime-models FILE...    # other models.json files
```

### Configuration preservation

Managed JSON/JSONC, zellij, and shell-block writes preserve existing file modes and the first `*.bak`, use same-directory atomic replacement, and reject symlink/non-regular configuration destinations. Malformed agent files are left unchanged with credential-safe diagnostics. Unrelated settings, sessions, auth files, and databases are preserved. A detected concurrent configuration change causes the write to be refused.

Host Prime models seed a missing workspace models file without changing the host file. The seed drops every `apiKey` and `headers` field, so no host API key reaches the container; the entrypoint's model policy restores the managed `x-opencode-session` header. Existing workspace models are authoritative. Shared skills are copied from the selected account's Pi skills staging directory into Prime; `PRIME_AGENT_CODING_AGENT_DIR` can explicitly select an alternate location.

## What setup.sh does (idempotent)

- Validates supported Debian/Ubuntu releases, target identity, and existing privileges
- `apt-get update` + installs base packages, including `libicu-dev` to provide the distro-matched ICU runtime required by Marksman
- Installs `zellij` v0.43.1 (arch-aware tarball)
- Installs checksum-verified Neovim from a pinned upstream release for LazyVim
- Installs a root-owned Node.js 24 distribution, `uv`, and AWS CLI v2
- Installs `prime-agent` (managed `opencode-go` models) and Claude Code (`claude`, npm `@anthropic-ai/claude-code@next`); removes a Codex CLI distribution installed by earlier runs
- Installs the language servers described above
- Installs a curated Prime skill set for the selected account: `setup-matt-pocock-skills`, `grill-me`, `grill-with-docs`, `grilling`, and `domain-modeling` from `mattpocock/skills`, plus `thermos`, `thermo-nuclear-review`, and `thermo-nuclear-code-quality-review` from `cursor/plugins`, next to the CodeGraph and Context7 routing skills. Whole skill collections are not installed; the list lives in `install_prime_agent_skills`. Context7 MCP is configured for Prime.
- Prompts for optional Context7 and Serper API keys when setup runs on a terminal, and reads `CONTEXT7_API_KEY` / `SERPER_API_KEY` otherwise, so headless runs never block. Keys are stored in the agent directory: `auth.json` for the bundled web search skill, and the Context7 MCP header in `settings.json`. Existing values are kept and key values are never printed; without a stored key Serper still supports `prime-agent` `/login`
- Installs `oh-my-zsh` unattended
- Clones `zsh-autosuggestions`, `zsh-syntax-highlighting`, `zsh-completions`, `zsh-autocomplete` and wires `~/.zshrc`
- Clones `LazyVim/starter` to `~/.config/nvim` if not present and does a best-effort `nvim --headless "+Lazy! sync"`
- Sets `zsh` as default shell via `chsh` (non-interactive)

To add or replace the Context7 and Serper keys later without a full rerun, run from a terminal:

```bash
bash -c 'source ~/overlord/setup.sh; TARGET_HOME="$HOME" PRIME_AGENT_CODING_AGENT_DIR="$HOME/.prime/agent" configure_prime_agent_api_keys'
```

Rerunning `setup.sh` is safe. Setup never deletes skills: remove any installed by an earlier version with `npx skills remove --global <name>`.

## Container details

- Image: `localhost/overlord-<workspace-slug>-<path-hash>:latest`
- Container: `overlord-<workspace-slug>-<path-hash>`; the hash derives from the canonical workspace path, so equal basenames do not collide.
- Host binds: only `workspace:/workspace` and workspace-local `.overlord/{zsh-data,prime-agent-data,claude-data}` at their corresponding container paths. Host `~/.ssh` and `~/.gitconfig` are not mounted. Configure Git identity in the repository or container when needed. No host API key is copied into a container: the launcher forwards no key variables (`OPENCODE_API_KEY` included) and seeds `models.json` without credential fields. Log in inside the container; `.overlord/prime-agent-data` and `.overlord/claude-data` keep those credentials across `fresh`/`purge`. Containers created by earlier launchers keep the `OPENCODE_API_KEY` they were created with until `overlord fresh`. Internet access remains available; this is host-filesystem isolation, not a network sandbox.
- Workspace and persisted-state mounts are verified before start, reuse, execution, or removal. Container mutations use inspected immutable IDs. Purge removes workspace-owned image tags, not shared image IDs; other workspaces' aliases and shared layers remain. Inspect failures are distinguished from confirmed absence.
- Docker uses the host UID/GID; rootless Podman maps the host user to container `33333:33333`. Entrypoint remaps image-owned files without traversing mounted paths, then drops privileges with `gosu`. Host file ownership, modes, and socket permissions are not repaired or broadened.
- SELinux container labeling is disabled for workspace binds to avoid relabeling host files with `:z`/`:Z`; this reduces SELinux isolation. The default seccomp policy remains enabled.
- Workspace setup prefers `setup-devcontainer.sh`, then `setup.sh`; it runs as container root with `SUDO_USER=overlord`. The shared installer drops to the selected account for user configuration. Custom project setup scripts are trusted code and receive no forced CLI flags.
- Use `overlord fresh` for a fresh container, or `overlord purge` to rebuild tools from the updated installer; simply restarting does not rerun completed workspace initialization.
- Claude Code's `~/.claude` is the workspace's `.overlord/claude-data` (created `0700`; it holds login credentials) and survives `fresh`/`purge`. Containers set `CLAUDE_CONFIG_DIR=/home/overlord/.claude`, so Claude Code keeps `.claude.json` (onboarding and account state) inside that directory instead of beside it in the unpersisted home. Containers created before this mount existed remain verifiable and removable; the next `overlord` recreates them with it, keeping all `.overlord/` state.
- Prime sessions, configuration, skills, and databases live in the workspace's `.overlord/prime-agent-data` directory and survive `fresh`/`purge`. Missing authored configuration and skills seed from image defaults without overwriting existing state or copying image sessions/auth databases.
- Because that directory outlives the image, seeding alone would freeze the model catalog of whichever image first created it. Every container start therefore re-applies the image installer's managed Prime model policy to `models.json`, so models added by an update (`overlord fresh` or `overlord purge`, then `overlord`) reach existing state. The merge keeps unrelated keys, including the selected model and reasoning level, and rewrites nothing once the file is current.
- Verified legacy basename containers can be adopted. Containers with extra mounts (including old OMP state, host SSH/config, or engine sockets), a changed socket opt-in, or a missing entrypoint contract are stopped and recreated before attachment. Missing required Prime/zsh/workspace mounts still refuse deletion. Existing host `.overlord/omp-agent-data` is left untouched but is no longer mounted or managed; unmounted OMP state inside old containers is no longer rescued. Export any needed container-only OMP data before migration. Use `overlord purge` to rebuild without OMP.

### Optional engine socket

No engine socket is mounted by default. To deliberately give container processes control of the host engine:

```bash
OVERLORD_ENGINE_SOCKET=/var/run/docker.sock overlord
```

This deliberately disables workspace-only isolation: engine authority can access other host paths and containers. Keep `OVERLORD_ENGINE_SOCKET` unset for isolated agents. The opt-in path must be an absolute, real local Unix socket that is also bindable at that path on the engine; Podman requires current-user ownership. Changing or removing the opt-in recreates an existing container before attachment. Entrypoint uses container-visible group membership without changing socket ownership or mode. Host engine selection is preserved throughout lifecycle commands; socket-specific `DOCKER_HOST` is set only inside an opted-in container.

Git trusts `/workspace` and explicit container administrator entries, not `safe.directory=*`. `/run/overlord.gitconfig` applies the scoped trust policy to subsequent exec sessions; host Git configuration is not mounted.

## Config

- `config/zellij-config.kdl` -> `/home/overlord/.config/zellij/config.kdl`
- `config/tool-versions.env` supplies shared tool pins; `bash setup.sh --help` documents installer options.
