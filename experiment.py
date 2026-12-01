import csv
import simulator
from dataclasses import fields, asdict

POLICIES: dict[str, type[simulator.CacheSimulator]] = {
    "fifo": simulator.FIFOCacheSimulator,
    "lru": simulator.LRUCacheSimulator,
    "lfu": simulator.LFUCacheSimulator,
    "monkey": simulator.MonkeyCacheSimulator,
    "aging_lfu": simulator.AgingLFUCacheSimulator,
}
RESOURCES = simulator.load_resources("resources.csv")
REQUESTS_TRACES: dict[str, list[simulator.Request]] = {
    f"{name}": simulator.load_requests(f"requests_{name}.csv")
    for name in ("repetitive", "mixed", "sequential")
} | {
    f"custom[entropy={entropy:.2f}, novelty_preference={novelty_preference:.2f}]": simulator.RandomRequestGenerator(
        seed=42,
        request_count=1000,
        entropy=entropy,
        novelty_preference=novelty_preference,
    ).generate(RESOURCES)
    for entropy in (0.2, 0.4, 0.6, 0.8, 1.0)
    for novelty_preference in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
}
CAPACITY_KIB: tuple[int, ...] = (100, 500, 1024, 2 * 1024, 5 * 1024, 10 * 1024)
HIT_LATENCY_MS = 5

with open("experiments.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=["capacity_bytes", "policy_id", "requests_trace_id", "client_id"] +
                   [field.name for field in fields(simulator.BuiltMetrics)]
    )
    writer.writeheader()

    for capacity_kib in CAPACITY_KIB:
        for policy_id, policy in POLICIES.items():
            for requests_trace_id, requests_trace in REQUESTS_TRACES.items():
                performance: simulator.PerformanceMetrics = policy(
                    inputs=simulator.Inputs(
                        resources=RESOURCES,
                        requests=requests_trace
                    ),
                    configuration=simulator.CacheConfiguration(
                        hit_latency_ms=HIT_LATENCY_MS,
                        size_bytes=capacity_kib * 1024
                    )
                ).simulate()

                for client_id, metrics in ({"": performance.total} | performance.clients).items():
                    writer.writerow(
                        {
                            "capacity_bytes": capacity_kib * 1024,
                            "policy_id": policy_id,
                            "requests_trace_id": requests_trace_id,
                            "client_id": client_id
                        } | asdict(metrics.build())
                    )
