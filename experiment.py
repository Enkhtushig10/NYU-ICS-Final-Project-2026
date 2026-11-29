import csv
from math import isclose
from pathlib import Path

import simulator

PROJECT_DIR = Path(__file__).resolve().parent
OUTPUT_DIR = PROJECT_DIR / "experiments"

RESOURCE_FILE = PROJECT_DIR / "resources.csv"
REQUEST_TRACE_FILES: tuple[str, ...] = (
    "requests_repetitive.csv",
    "requests_mixed.csv",
    "requests_sequential.csv",
)

POLICIES: dict[str, type[simulator.CacheSimulator]] = {
    "FIFO": simulator.FIFOCacheSimulator,
    "LRU": simulator.LRUCacheSimulator,
    "LFU": simulator.LFUCacheSimulator,
    "RANDOM": simulator.MonkeyCacheSimulator,
    "AGINGLFU": simulator.AgingLFUCacheSimulator,
}

CAPACITY_KIB: tuple[int, ...] = (100, 500, 1024, 2 * 1024, 5 * 1024, 10 * 1024)
HIT_LATENCY_MS = 5

ENTROPY_VALUES: tuple[float, ...] = (0.2, 0.4, 0.6, 0.8, 1.0)
POPULARITY_VALUES: tuple[float, ...] = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
SYNTHETIC_REQUEST_COUNT = 1000
SYNTHETIC_SEED = 42

METRIC_KEYS: tuple[str, ...] = (
    "cache_hit_ratio",
    "byte_hit_ratio",
    "average_response_time_ms",
    "origin_server_traffic_kib",
    "cache_evictions",
    "oversized_resource_requests",
    "average_cache_utilization",
)
PERFORMANCE_FIELDS: tuple[str, ...] = (
    "workload",
    "capacity_kib",
    "capacity_bytes",
    "policy",
    "request_count",
    "request_bytes",
    *METRIC_KEYS,
)
SYNTHETIC_FIELDS: tuple[str, ...] = (
    "entropy",
    "popularity",
    "capacity_kib",
    "capacity_bytes",
    "policy",
    "request_count",
    "request_bytes",
    *METRIC_KEYS,
)
BEST_POLICY_FIELDS: tuple[str, ...] = (
    "workload",
    "capacity_kib",
    "capacity_bytes",
    "best_policy",
    "tied_policies",
    *METRIC_KEYS,
)

def measure(
    resources: list[simulator.Resource],
    requests: list[simulator.Request],
    capacity_kib: int,
    hit_latency_ms: int = HIT_LATENCY_MS,
) -> list[dict[str, str | int | float]]:
    inputs = simulator.Inputs(resources=resources, requests=requests)
    configuration = simulator.CacheConfiguration(
        hit_latency_ms=hit_latency_ms,
        size_bytes=capacity_kib * 1024,
    )

    rows: list[dict[str, str | int | float]] = []
    for policy_name, simulator_class in POLICIES.items():
        total = simulator_class(inputs=inputs, configuration=configuration).simulate().total
        rows.append({
            "capacity_kib": capacity_kib,
            "capacity_bytes": configuration.size_bytes,
            "policy": policy_name,
            "request_count": total.request_count,
            "request_bytes": total.request_bytes,
            **total.as_dict(),
        })
    return rows

def run_workload_study(
    resources: list[simulator.Resource],
    capacities_kib: tuple[int, ...] = CAPACITY_KIB,
) -> list[dict[str, str | int | float]]:
    requests_by_workload = {
        Path(trace_file).stem.removeprefix("requests_"): simulator.load_requests(PROJECT_DIR / trace_file)
        for trace_file in REQUEST_TRACE_FILES
    }

    rows: list[dict[str, str | int | float]] = []
    for workload, requests in requests_by_workload.items():
        for capacity_kib in capacities_kib:
            for row in measure(resources, requests, capacity_kib):
                rows.append({"workload": workload, **row})
    return rows

def run_synthetic_study(
    resources: list[simulator.Resource],
    entropies: tuple[float, ...] = ENTROPY_VALUES,
    popularities: tuple[float, ...] = POPULARITY_VALUES,
    capacities_kib: tuple[int, ...] = CAPACITY_KIB,
    request_count: int = SYNTHETIC_REQUEST_COUNT,
    seed: int = SYNTHETIC_SEED,
) -> list[dict[str, str | int | float]]:
    rows: list[dict[str, str | int | float]] = []
    for entropy in entropies:
        for popularity in popularities:
            requests = simulator.RandomRequestGenerator(
                seed=seed,
                request_count=request_count,
                entropy=entropy,
                novelty_preference=popularity,
            ).generate(resources)
            for capacity_kib in capacities_kib:
                for row in measure(resources, requests, capacity_kib):
                    rows.append({
                        "entropy": entropy,
                        "popularity": popularity,
                        **row,
                    })
    return rows

def build_matrix(
    rows: list[dict[str, str | int | float]],
    key_fields: tuple[str, ...],
) -> tuple[list[dict[str, str | int | float]], tuple[str, ...]]:
    fieldnames = [*key_fields]
    for policy in POLICIES:
        fieldnames.extend(f"{policy}_{metric}" for metric in METRIC_KEYS)

    matrix: dict[tuple[str | int | float, ...], dict[str, str | int | float]] = {}
    for row in rows:
        key = tuple(row[field] for field in key_fields)
        entry = matrix.setdefault(key, {field: row[field] for field in key_fields})
        for metric in METRIC_KEYS:
            entry[f"{row['policy']}_{metric}"] = row[metric]

    return [matrix[key] for key in sorted(matrix)], tuple(fieldnames)


def build_best_policy_rows(
    rows: list[dict[str, str | int | float]],
) -> list[dict[str, str | int | float]]:
    def ranking(row: dict[str, str | int | float]) -> tuple[float, float, float]:
        return (
            -float(row["cache_hit_ratio"]),
            float(row["average_response_time_ms"]),
            float(row["origin_server_traffic_kib"]),
        )

    groups: dict[tuple[str, int], list[dict[str, str | int | float]]] = {}
    for row in rows:
        groups.setdefault((str(row["workload"]), int(row["capacity_kib"])), []).append(row)

    best_rows: list[dict[str, str | int | float]] = []
    for (workload, capacity_kib), group in sorted(groups.items()):
        best_ranking = min(ranking(row) for row in group)
        winners = [
            row for row in group
            if all(
                isclose(value, best, rel_tol=1e-9)
                for value, best in zip(ranking(row), best_ranking)
            )
        ]
        winner = winners[0]
        best_rows.append({
            "workload": workload,
            "capacity_kib": capacity_kib,
            "capacity_bytes": int(winner["capacity_bytes"]),
            "best_policy": str(winner["policy"]) if len(winners) == 1 else "TIE",
            "tied_policies": "|".join(str(row["policy"]) for row in winners),
            **{metric: winner[metric] for metric in METRIC_KEYS},
        })

    return best_rows


def write_csv(
    rows: list[dict[str, str | int | float]],
    path: Path,
    fieldnames: tuple[str, ...],
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(fieldnames))
        writer.writeheader()
        writer.writerows(rows)
    return path


if __name__ == "__main__":
    resources = simulator.load_resources(RESOURCE_FILE)

    # Yulin: the three standard workloads at six capacities.
    performance_rows = run_workload_study(resources)
    write_csv(
        performance_rows,
        OUTPUT_DIR / "performance_results.csv",
        PERFORMANCE_FIELDS,
    )
    for workload in dict.fromkeys(str(row["workload"]) for row in performance_rows):
        workload_rows = [row for row in performance_rows if row["workload"] == workload]
        write_csv(
            workload_rows,
            OUTPUT_DIR / f"performance_{workload}.csv",
            PERFORMANCE_FIELDS,
        )

    matrix_rows, matrix_fields = build_matrix(
        performance_rows,
        ("workload", "capacity_kib", "capacity_bytes"),
    )
    write_csv(matrix_rows, OUTPUT_DIR / "performance_matrix.csv", matrix_fields)
    write_csv(
        build_best_policy_rows(performance_rows),
        OUTPUT_DIR / "best_policy_summary.csv",
        BEST_POLICY_FIELDS,
    )

    # Yulin: generated traces sweeping entropy and popularity.
    synthetic_rows = run_synthetic_study(resources)
    write_csv(synthetic_rows, OUTPUT_DIR / "synthetic_results.csv", SYNTHETIC_FIELDS)

    synthetic_matrix_rows, synthetic_matrix_fields = build_matrix(
        synthetic_rows,
        ("entropy", "popularity", "capacity_kib", "capacity_bytes"),
    )
    write_csv(
        synthetic_matrix_rows,
        OUTPUT_DIR / "synthetic_matrix.csv",
        synthetic_matrix_fields,
    )
