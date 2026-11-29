# GitGoodBench → Harbor Adapter

## Overview

GitGoodBench is a benchmark of Git tasks mined from open-source Python, Java and Kotlin repositories. This adapter converts its three scenarios:

| Scenario | The agent has to | Scoring | Lite | Converted | Full | Converted |
|----------|------------------|---------|------|-----------|------|-----------|
| Merge conflict resolution | resolve the conflicts of a real merge and conclude it | Exact match with the original merge commit | 60 | 60 | 450 | 445 |
| Interactive rebase | clean up the last 3 to 6 commits of a branch in a paused interactive rebase | LLM judge | 60 | 59 | 450 | 449 |
| Iterative committing | split the uncommitted changes of such commits into small commits | LLM judge | 60 | 59 | 450 | 449 |

The judge compares the agent's history with the original developer's twice, with the positions swapped, and the task is solved only if it prefers the agent's history both times.

The proposed dataset is GitGoodBench Lite, 178 tasks: the set the paper reports its baseline on, without one sample the original harness cannot set up. `--split full` generates the 1,343 tasks of the full dataset. They pass the oracle, have no parity run and are not part of the proposed dataset.

Agents work in a shell instead of the original custom tools, the commits to be reproduced are not in the agent's container, and the merge verifier also requires both merge parents in the branch history. [Notes & Caveats](#notes--caveats) lists every difference from the original benchmark.

## What is GitGoodBench?

GitGoodBench ([paper](https://aclanthology.org/2025.realm-1.19/), [repository](https://github.com/JetBrains-Research/git-good-bench)) by JetBrains Research was presented at REALM 2025, co-located with ACL 2025. With GPT-4o and custom tools the paper reports Lite solve rates of 13.33% (merge), 26.67% (interactive rebase) and 23.33% (iterative committing), 21.11% overall.

- Metric: solve rate
- Source: [`JetBrains/git_good_bench-lite`](https://huggingface.co/datasets/JetBrains/git_good_bench-lite) at `086d113d9e584ad0dde7cd08a693b17546800f2d` and [`JetBrains/git_good_bench`](https://huggingface.co/datasets/JetBrains/git_good_bench) at `09ea69bd80fe88ad86a0919fc57b0eb357b6b04f`, pinned in `adapter.py`
- License: Apache-2.0 for the dataset; Apache-2.0, MIT or BSD for the source repositories

## Adapter Features

- One task per `merge` sample and two per `file_commit_chain` sample, in the starting state the original harness creates
- Original prompts with the scenario context; only the section on the custom tools is replaced
- Verifiers ported from the original `Evaluator`, run in a separate container
- Agent container without the commits to be reproduced; agent network limited to model APIs
- Oracle solution for every task

## Generated Task Structure

```
gitgoodbench/
├── <sample>-merge-NNNN/      # Merge conflict resolution
│   ├── task.toml             # Separate verifier, `.git` handed over as artifact
│   ├── instruction.md        # Original prompt with the conflict hunks
│   ├── environment/          # Dockerfile, setup_scenario.py, scenario.json
│   ├── solution/             # solve.sh, ground_truth.bundle
│   └── tests/                # Dockerfile, test.sh, evaluate.py, config.json
├── <sample>-chunk/           # Iterative committing
│   ├── environment/          # + setup_chain.py, file_changes.patch, all_changes.patch
│   ├── solution/             # solve.sh, ground_truth.bundle (the original commits)
│   └── tests/                # + fetch_ground_truth.py, evaluate_history.py, judge.py
└── <sample>-rebase/          # Interactive rebase: as -chunk, without patch files and bundle
```

Task names are `jetbrains/gitgoodbench__<task-id>`, for example `jetbrains/gitgoodbench__spulec-freezegun-merge-0000`. A `file_commit_chain` sample gives `<sample>-chunk` and `<sample>-rebase`.

## Run Evaluation / Harness

### Using Registry (after publishing)

```bash
# Oracle
ORACLE_MODE=true harbor run -d jetbrains/gitgoodbench

# Agent (OPENAI_API_KEY is for the LLM judge)
export OPENAI_API_KEY="your_api_key"
harbor run -d jetbrains/gitgoodbench -a <agent-name> -m <model-name>

# Single task
harbor run -t jetbrains/gitgoodbench__spulec-freezegun-merge-0000 -a <agent-name> -m <model-name>
```

### Using Job Configuration

```bash
ORACLE_MODE=true harbor run -c src/gitgoodbench/run_gitgoodbench.yaml
```

### Using Local Dataset Path

```bash
harbor run -p datasets/gitgoodbench -a <agent-name> -m <model-name>
```

### Individual Trial

```bash
harbor trial start -p datasets/gitgoodbench/spulec-freezegun-merge-0000 -a <agent-name> -m <model-name>
```

The agent can reach `api.anthropic.com` and `api.openai.com` only; add another provider with `--allow-agent-host <host>`. The verifier of the two judge-scored scenarios calls the judge through an OpenAI-compatible chat completions API and reads these variables from the environment of `harbor run`. Merge tasks need none.

| Variable | Required | Meaning |
|----------|----------|---------|
| `OPENAI_API_KEY` | For agent runs | API key of the judge |
| `OPENAI_BASE_URL` | No | Endpoint of the judge (default `https://api.openai.com/v1`) |
| `JUDGE_MODEL` | No | Judge model (default `gpt-4o`, the model of the paper's baseline) |
| `ORACLE_MODE` | For oracle runs | `true` counts the original history as solved without asking the judge |

## Usage: Create Task Directories

```bash
cd src/gitgoodbench

uv run gitgoodbench                                           # All 178 tasks into datasets/gitgoodbench
uv run gitgoodbench --limit 10                                # A subset
uv run gitgoodbench --task-ids spulec-freezegun-merge-0000    # Specific tasks
uv run gitgoodbench --scenario-types merge                    # One scenario: merge, rebase or chunk
```

Other flags: `--output-dir`, `--overwrite`, `--dataset-path` (a local export of the samples) and `--split full` (1,343 tasks, written to `datasets/gitgoodbench-full`).

## Comparison with Original Benchmark (Parity)

The baseline agent of the paper cannot be run: its LLM client, agent loop and data source are not in the released code, which the first author confirmed. The original side is therefore a reference harness that adds those pieces and runs a standard CLI agent in the original scenario container, with the original setup and scoring. Both sides ran mini-swe-agent 2.4.6 with litellm 1.111.0 and `deepseek-v4.1-flash`, served as `deepseek-v4-1-flash-261017`, 3 runs over all 178 tasks. The judge was requested under the same name.

| Agent | Model | Metric | Runs | Dataset Size | Original (mean ± SEM) | Harbor (mean ± SEM) |
|-------|-------|--------|------|--------------|-----------------------|---------------------|
| mini-swe-agent@2.4.6 | deepseek-v4-1-flash-261017 | Solve rate (%) | 3 | 178 (100%) | 45.51 ± 1.4864 | 44.19 ± 0.9909 |

| Scenario | Tasks | Original (mean ± SEM) | Harbor (mean ± SEM) |
|----------|-------|-----------------------|---------------------|
| Merge | 60 | 37.22 ± 1.4699 | 38.33 ± 1.9245 |
| Interactive rebase | 59 | 54.24 ± 3.3898 | 51.98 ± 0.5650 |
| Iterative committing | 59 | 45.20 ± 0.5650 | 42.37 ± 2.9357 |

Per-run solve rates: original 42.70, 46.07, 47.75; Harbor 42.70, 46.07, 43.82. The run ranges overlap overall and in every scenario, and 176 of the 178 tasks differ by at most one run.

[`parity/README.md`](parity/README.md) has the setup, the differences between the two sides, the repeated runs, the judge checks and the revision each experiment used. Two points deviate from the adapter guide:

- **Order of the runs**: The guide asks for a check on 5 to 10 tasks, then one full run, then three. Here each side ran 3 tasks as a check, and the three full runs were then started together on both sides.
- **Model id**: `deepseek-v4.1-flash` is an alias and the endpoint offers no dated id. All 1,068 runs report `deepseek-v4-1-flash-261017` for the agent. For the judge the id was saved only in the 16 requests that failed, which name the same id; for its other requests it is not known.

Links:
- Original benchmark: [JetBrains-Research/git-good-bench](https://github.com/JetBrains-Research/git-good-bench/tree/b11ae6cd92be2b8b96e237d379427e04ad59c455) at `b11ae6c`
- Reference harness: [YanggWendy/git-good-bench](https://github.com/YanggWendy/git-good-bench/tree/7ea93150b242e20f87f2ce88cc557a6e0fa2ed5c) at `7ea9315`
- [Adapter PR](https://github.com/harbor-framework/adapters/pull/78) and [dataset PR](https://github.com/harbor-framework/harbor-datasets/pull/277)
- Parity artifacts: [parity-experiments PR 281](https://huggingface.co/datasets/harborframework/parity-experiments/discussions/281). That repository does not accept uploads at the moment, so the files are at [yanggwendy/gitgoodbench-parity](https://huggingface.co/datasets/yanggwendy/gitgoodbench-parity/tree/809622b11177faee28549b6034a9c00b122e94d9/adapters/gitgoodbench), revision `809622b`, in the same layout.

### Oracle Verification

On Daytona with Harbor 0.27.0 and `ORACLE_MODE=true`:

| Split | Merge | Interactive rebase | Iterative committing | Total |
|-------|-------|--------------------|----------------------|-------|
| Lite, the proposed dataset | 60/60 | 59/59 | 59/59 | 178/178 (100%) |
| Full, `--split full` | 445/445 | 449/449 | 449/449 | 1,343/1,343 (100%) |

The Lite run is on the current task files. The Full run predates the last verifier change; its saved repositories were graded again with the current verifier and all get the same verdict. The original side passes as well: 60/60 merge samples and both scenarios of the 59 `file_commit_chain` samples.

For a merge task the oracle commits the ground-truth merge. For the other two scenarios it leaves the original history, which the judge can only call a tie, unsolved by the rule of the paper. The first author [agreed](https://github.com/harbor-framework/harbor/pull/3327#issuecomment-5905634867) that a tie may count as solved, so `ORACLE_MODE=true` accepts exactly the original commits without asking the judge. An oracle run therefore does not test the judge path. The parity runs do, on all 118 judge-scored Lite tasks, and so do the unit tests with fixed judge answers.

Negative controls: on Daytona, ten wrong submissions for one merge task, `spulec-freezegun-merge-0000`, scored 0 and its reference solution scored 1 (`parity/results/verifier-controls-harbor-daytona.json`, with the merge verifier before its last change). The unit tests (`uv run --with pytest pytest tests`) run both verifiers on local repositories: forged or unreadable Git data is not solved, a judge without a verdict leaves no reward, and an empty or incomplete history is left to the judge, as in the original.

### Reproduction

```bash
export OPENAI_API_KEY="your_api_key"
export OPENAI_BASE_URL="your_openai_compatible_endpoint"
export JUDGE_MODEL=deepseek-v4.1-flash

# Harbor side: generate the 178 tasks, then 3 attempts on Daytona with Harbor 0.27.0
cd src/gitgoodbench && uv run gitgoodbench && cd ../..
uvx --from 'harbor[daytona]==0.27.0' harbor run -c src/gitgoodbench/parity/run_gitgoodbench_parity.yaml

# Original side: reference harness at the revision of the runs
git clone https://github.com/YanggWendy/git-good-bench.git && cd git-good-bench
git checkout 7ea93150b242e20f87f2ce88cc557a6e0fa2ed5c
docker build -f docker/cli-agent.Dockerfile --build-arg BASE_IMAGE=ubuntu:24.04 -t gitgoodbench-cli-agent .
pip install docker datasets "mini-swe-agent==2.4.6" "litellm==1.111.0"

# The 119 converted Lite samples: all but the excluded one
python - <<'EOF' > lite-sample-ids.txt
from datasets import load_dataset
ids = load_dataset("JetBrains/git_good_bench-lite", split="train",
                   revision="086d113d9e584ad0dde7cd08a693b17546800f2d")["id"]
print("\n".join(sorted(i for i in ids if i != "coil_kt_coil_file_commit_chain_0003")))
EOF

python -m src.agent_client.run_cli_agent_benchmark --agent mini-swe-agent \
    --model openai/deepseek-v4.1-flash --image gitgoodbench-cli-agent \
    --scenario-types merge chunk rebase --sample-ids $(cat lite-sample-ids.txt) \
    --hide-ground-truth --runs 3 --run-name mswea-deepseek-v4.1-flash-lite
python -m src.agent_client.summarize_cli_agent_results results/mswea-deepseek-v4.1-flash-lite/results.jsonl
```

These commands are the configuration of the reported runs, with two exceptions: the Harbor tasks of the runs were generated at adapter commit `e3938d7`, whose verifier gives the same verdicts as the current one (`parity/README.md`), and `extra_allowed_hosts` in the parity job file names the endpoint host of the runs, to be replaced with yours.

For a new parity run, change four things:

- Build the harness image on its default base (omit `--build-arg`), which has Python like the Harbor image.
- Use the head of the `harbor-parity` branch, which records the model id that served the judge.
- Use a model that can be requested by a dated id, for the agent and the judge.
- Follow the order of the adapter guide: a check on 5 to 10 tasks, one full run, then three.

## Notes & Caveats

- **Shell instead of custom tools**: The tool section of each prompt is replaced by where the checkout is and how to finish the task with Git; the rest is unchanged. For interactive rebase, `reword` and `squash` are written as `pick` or `fixup` followed by `exec git commit --amend -m`, as the original tool writes them, because no editor is available.
- **Merge scoring**: Same tree comparison as the original, and the same requirement that the merge is concluded: the original reads `git status`, the verifier reads the index and the merge state files. In addition both merge parents must be in the branch history, so committing the right files without merging does not count. This decided no verdict in the parity runs.
- **Judge scoring**: Same prompt and rule as the original `Evaluator`. Both histories are rendered with `git show`, newest commit first; for iterative committing only the diff of the scenario's file is shown. An interactive rebase still in progress is unsolved.
- **Judge limitations**: Inherited from the benchmark; the scoring is unchanged. Nothing checks that the agent committed all the changes, and commit messages and diffs go into the judge's request as they are. In checks with the judge of the parity runs it rejected empty histories and ignored a note addressed to the evaluator, but accepted a history with changes missing in 2 of 8 requests. At temperature 0 it does not always repeat a verdict: of 46 saved histories judged once more, 43 got the same reward. `parity/README.md` has the checks.
- **Judge model**: The paper names none; its baseline is GPT-4o, so `JUDGE_MODEL` defaults to `gpt-4o`, asked at temperature 0 with the original response schema. If the judge cannot be reached or gives no verdict, no reward is written and the trial ends with an error. `verifier/details.json` records the model id the endpoint reports.
- **`ORACLE_MODE`**: For oracle runs only. In an agent run it would let an interactive rebase that changes nothing pass.
- **Verifier**: Runs in its own container (`environment_mode = "separate"`) on the `.git` directory the agent left, saved by Harbor as `artifacts/repo.git`. It takes trees and parents from commit objects whose content matches their id, and does not use the agent's Git configuration, hooks or any ref but the graded branch. The unit tests cover a forged commit-graph, replacement refs, grafts, a tampered commit, hostile configuration and repositories Git cannot read; each ends in a verdict that follows the real commits. The original commits of a judge-scored task are fetched into the verifier image at build time.
- **Ground truth**: The agent's container holds only the history the scenario needs, in `/opt/scenario/history.git`, borrowed through Git alternates. The build prunes the original merge commit and fails if it is still present; its id stays in a lower image layer (`scenario.json`) that the container does not show. For iterative committing the build fetches only the commit before the chain, and a unit test checks that the original commits are absent; in an interactive rebase they are the agent's input. With open network access an agent could fetch the answer from GitHub, hence the allowlist. A scan of the parity trajectories found no run using a hidden commit id. With so few commits, diffs and the rebase todo list show 7-character ids where a full clone shows up to 10.
- **Parity environment**: The original-side container of the parity runs had no Python (`python: not found` in 359 of its 534 runs), while the Harbor image has it. In 111 of the 177 interactive rebase runs of the original side a step stopped on a "local changes would be overwritten" error that no Harbor run shows; the cause was not tracked down. See `parity/README.md`.
- **Build-time checks**: The image build replays the merge and fails if its conflict hunks differ from the ones quoted in the instruction. For all 508 converted `file_commit_chain` samples the patch files and the quoted commits are byte for byte what the original setup produces.
- **Excluded samples** (`EXCLUDED_SAMPLES` in `adapter.py`): Seven samples are not converted, one in Lite and six in Full. A `file_commit_chain` sample gives two tasks, so Lite has 178 of the 180 scenarios of the paper and Full 1,343 of 1,350.
  - `coil-kt-coil-file-commit-chain-0003` (Lite): the repository's `.gitattributes` marks every file as text with LF line endings, so binary files it does not list as binary (`.mp4`, `.gif`, `.heic`, `.ico`) show as modified right after a checkout. The original harness cannot start the rebase (`cannot rebase: You have unstaged changes`), and the patch files of iterative committing would contain unrelated changes.
  - `elastic-elasticsearch-hadoop-file-commit-chain-0001` (Full): the changes are not valid UTF-8, which the original harness cannot read.
  - `alluxio-alluxio-merge-0000`, `pinterest-teletraan-merge-0003` and `spring-projects-spring-security-merge-0036` (Full): replaying the merge gives fewer conflict hunks than the dataset records (1 of 2, 2 of 5 and 5 of 6, with Git 2.39 and 2.50), so the instruction cannot quote the recorded hunks.
  - `apache-sedona-merge-0000` (Full): the files the dataset lists as conflicted are not in conflict.
  - `microsoft-olive-merge-0000` (Full): the repository is no longer on GitHub.
- **Dataset irregularities**: `micrometer-metrics-micrometer-merge-0054` and `mockito-mockito-merge-0002` have one conflict the dataset does not list, recorded in `task.toml` under `metadata.unlisted_conflict_files` (25 tasks in Full). `montrealcorpustools-montreal-forced-aligner-file-commit-chain-0000` has 0 hunks to commit, as in the original prompt; Full has two more such samples.
- **Long instructions**: An interactive rebase instruction quotes every commit of the rebase, up to 88 KB in Lite. Four instructions in Full exceed 128 KB, more than one command line argument can hold on Linux: both tasks of `apache-groovy-file-commit-chain-0000` and the rebase tasks of `apache-iceberg-file-commit-chain-0003` and `mekanism-mekanism-file-commit-chain-0005`.
- **Images**: Git 2.39 from Debian bookworm; other versions can cut conflict hunks differently. Builds fetch history from GitHub and can take several minutes and a few GB of disk; the tasks request 10 GB.
- **Earlier experiment**: A first parity experiment covered the 60 merge tasks only. Its final repositories were not saved, so its runs cannot be graded again; see [`parity/earlier-merge-experiment.md`](parity/earlier-merge-experiment.md).

## Installation / Prerequisites

- Python 3.13+ and `uv`
- `git`, with access to GitHub and HuggingFace
- An environment that supports per-phase network policies: Docker on Linux, OrbStack, Daytona, E2B or Modal
- Harbor 0.27.0 or newer, for the separate verifier
- API keys for the evaluated agent and model, and `OPENAI_API_KEY` for the LLM judge

## Troubleshooting

- **`could not fetch <commit>` during generation or image build**: GitHub is unreachable or rate limiting; run again. If the commit was removed upstream, the sample cannot be built.
- **`network_mode='allowlist' is not supported by docker environment`**: Docker Desktop for macOS cannot enforce the allowlist. Use OrbStack, a Linux host or Daytona (`-e daytona`).
- **Image build fails with `The conflict hunks in the image differ`**: The Git in the image cut the conflicts differently from the Git that generated the task. Regenerate the task.
- **`OPENAI_API_KEY is not set`, or the oracle scores 0 on the judge-scored tasks**: Set `OPENAI_API_KEY` for agent runs, or `ORACLE_MODE=true` for an oracle run.
- **A trial scored 0**: `verifier/details.json` records what the verifier found, including both answers of the judge. `verifier/agent_history.txt` and `verifier/ground_truth_history.txt` are the two histories it compared.

## Citation

```bibtex
@inproceedings{lindenbauer-etal-2025-gitgoodbench,
    title = "{G}it{G}ood{B}ench: A Novel Benchmark For Evaluating Agentic Performance On Git",
    author = "Lindenbauer, Tobias  and
      Bogomolov, Egor  and
      Zharov, Yaroslav",
    booktitle = "Proceedings of the 1st Workshop for Research on Agent Language Models (REALM 2025)",
    month = jul,
    year = "2025",
    address = "Vienna, Austria",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2025.realm-1.19/",
    doi = "10.18653/v1/2025.realm-1.19",
    pages = "272--288"
}
```

## Authors & Contributions

This adapter is developed and maintained by [Wenting Yang](mailto:yanggwendy0213@gmail.com).

**Issues and Contributions:**

- Submit Issues and Pull Requests to the main repository
- Follow the project's coding style and commit guidelines

## Acknowledgement

API inference compute for running parity tests is generously supported by [2077AI](https://www.2077ai.com/).
