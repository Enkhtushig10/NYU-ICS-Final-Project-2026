# Shared Web Cache Simulator — Group 15

A trace-driven simulator of the shared HTTP proxy cache described in the ICS final project.

This project is structured with uv, a famous python package and virtual environement manager.
Similar with containers, it makes sure your python version and third-party pacakges are the same
as ours.

The implementaion of simulator is in `simulator.py` and codes for experiments are in `experiemnt.py`

## The custom policy: AgingLFU

Besides the standard policies, we inplemented our custom policy Aging LFU.

The idea is that a cache should not admit everything, and that popularity must be allowed to
change. On every request:

```text
for every known resource i: w_i ← 0.985 · w_i            # exponential decay
w_r ← w_r + 1                                            # r = requested resource

if r is cached: serve from cache
else:
    victims ← residents in ascending w, until free space ≥ size(r)
    if victims ≠ ∅  and  w_r < 1.4 · Σ w_victim:
        reject admission                                 # miss, paid, nothing cached
    else:
        evict victims, insert r
```

Parameters live as dataclass defaults on `AgingLFUCacheSimulator` and can be overridden through
the constructor:

| Parameter | Value | Meaning |
|---|---|---|
| `decay_factor` | `1 - 0.015` = **0.985** | fraction of a weight that survives one request |
| `legacy_bias` | **1.4** | how much hotter a new resource must be than the total heat it would displace |
