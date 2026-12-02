"""Draw the sample of hard GitGoodBench Full tasks for the second parity experiment.

Usage: uv run --with datasets python select_sample.py <adapter src dir> <output json>

The pool is every sample of JetBrains/git_good_bench labelled ``hard`` upstream,
without the samples the adapter excludes and without samples whose commits
GitGoodBench Lite already covers. From each sample type (merge,
file_commit_chain) 40 samples are drawn with a fixed seed, split evenly over the
three languages and with at most one sample per repository. A merge sample is
one task; a file_commit_chain sample is two tasks (interactive rebase and
iterative committing), as in Lite. That gives 40 tasks per scenario.
"""

import ast
import json
import random
import sys
from collections import Counter
from pathlib import Path

from datasets import load_dataset

SEED = 20261130
PER_TYPE = 40
RESERVES_PER_STRATUM = 3
FULL = ("JetBrains/git_good_bench", "09ea69bd80fe88ad86a0919fc57b0eb357b6b04f")
LITE = ("JetBrains/git_good_bench-lite", "086d113d9e584ad0dde7cd08a693b17546800f2d")
TYPES = ("merge", "file_commit_chain")


def scenario(row):
    value = row["scenario"]
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError:
        return ast.literal_eval(value)


def main(adapter_src, output):
    sys.path.insert(0, adapter_src)
    # The adapter's own exclusion list and its mapping from sample id to task id.
    from gitgoodbench.adapter import EXCLUDED_SAMPLES, sanitize_task_id as task_id

    full = load_dataset(FULL[0], split="train", revision=FULL[1])
    lite = load_dataset(LITE[0], split="train", revision=LITE[1])

    lite_merges, lite_files = set(), set()
    for row in lite:
        s = scenario(row)
        if row["sample_type"] == "merge":
            lite_merges.add((row["name"], s["merge_commit_hash"]))
            lite_merges.update((row["name"], parent) for parent in s["parents"])
        else:
            lite_files.add((row["name"], s["file"]))

    skipped = {"excluded by the adapter": [], "commits covered by Lite": []}
    pool = {t: {} for t in TYPES}
    for row in full:
        if row["difficulty"] != "hard":
            continue
        s = scenario(row)
        if task_id(row["id"]) in EXCLUDED_SAMPLES:
            skipped["excluded by the adapter"].append(row["id"])
            continue
        if row["sample_type"] == "merge":
            commits = [s["merge_commit_hash"], *s["parents"]]
            covered = any((row["name"], c) in lite_merges for c in commits)
        else:
            covered = (row["name"], s["file"]) in lite_files
        if covered:
            skipped["commits covered by Lite"].append(row["id"])
            continue
        pool[row["sample_type"]].setdefault(row["programming_language"], []).append(
            (row["id"], row["name"])
        )

    rng = random.Random(SEED)
    selected, reserves, strata = {}, {}, {}
    for sample_type in TYPES:
        languages = sorted(pool[sample_type])
        base, extra = divmod(PER_TYPE, len(languages))
        # The remainder goes to the languages with the largest pools.
        by_size = sorted(languages, key=lambda l: (-len(pool[sample_type][l]), l))
        quota = {l: base + (1 if l in by_size[:extra] else 0) for l in languages}
        used_repositories = set()
        for language in languages:
            candidates = sorted(pool[sample_type][language])
            rng.shuffle(candidates)
            key = f"{sample_type}/{language}"
            selected[key], reserves[key] = [], []
            for sample_id, repository in candidates:
                if repository in used_repositories:
                    continue
                if len(selected[key]) < quota[language]:
                    selected[key].append(sample_id)
                elif len(reserves[key]) < RESERVES_PER_STRATUM:
                    reserves[key].append(sample_id)
                else:
                    break
                used_repositories.add(repository)
            strata[key] = {"pool": len(candidates), "selected": len(selected[key])}

    def tasks_of(sample_ids_by_stratum):
        tasks = {"merge": [], "rebase": [], "chunk": []}
        for key, sample_ids in sample_ids_by_stratum.items():
            for sample_id in sample_ids:
                if key.startswith("merge/"):
                    tasks["merge"].append(task_id(sample_id))
                else:
                    tasks["rebase"].append(task_id(sample_id) + "-rebase")
                    tasks["chunk"].append(task_id(sample_id) + "-chunk")
        return {scenario_type: sorted(ids) for scenario_type, ids in tasks.items()}

    tasks = tasks_of(selected)
    result = {
        "dataset": FULL[0],
        "dataset_revision": FULL[1],
        "lite_dataset_revision": LITE[1],
        "seed": SEED,
        "rule": (
            "Pool: samples labelled hard, without the adapter's excluded samples and "
            "without samples whose commits Lite covers (a merge that shares its merge "
            "commit or a parent with a Lite merge of the same repository; a "
            "file_commit_chain on a file that a Lite chain of the same repository "
            "uses). Per sample type, languages in alphabetical order, 40 samples "
            "split evenly with the remainder to the largest pool; the sorted ids of "
            "a language are shuffled with random.Random(seed), one generator for the "
            "whole draw, and taken in that order, skipping a repository already "
            "taken for that sample type. The next ids in the same order are the "
            "reserves."
        ),
        "strata": strata,
        "skipped": {reason: sorted(ids) for reason, ids in skipped.items()},
        "selected_samples": selected,
        "reserve_samples": reserves,
        "tasks": tasks,
        "counts": {scenario_type: len(ids) for scenario_type, ids in tasks.items()},
    }
    Path(output).write_text(json.dumps(result, indent=2) + "\n")

    repositories = Counter()
    for key, sample_ids in selected.items():
        repositories[key.split("/")[0]] += len(sample_ids)
    print(json.dumps({"counts": result["counts"], "strata": strata,
                      "skipped": {k: len(v) for k, v in skipped.items()}}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
