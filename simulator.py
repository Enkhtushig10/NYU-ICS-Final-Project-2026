import csv
import argparse
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from enum import Enum, auto
from collections import defaultdict
from random import Random
from typing import Union

@dataclass(frozen = True, kw_only = True)
class CacheConfiguration:
    hit_latency_ms: int
    size_bytes: int

@dataclass(frozen = True, kw_only = True)
class Location:
    host: str
    path: str

@dataclass(frozen = True, kw_only = True)
class Resource:
    location: Location
    size_bytes: int
    latency_ms: int

    @staticmethod
    def resolve(location: Location, resources: list[Resource]) -> Resource:
        for resource in resources:
            if resource.location == location:
                return resource
        raise ValueError(f"Resource not found: location = {location}")

@dataclass(frozen = True, kw_only = True)
class Request:
    location: Location
    client: str

@dataclass(frozen = True, kw_only = True)
class Inputs:
    resources: list[Resource]
    requests: list[Request]

@dataclass(frozen = True)
class CacheHit:
    pass

@dataclass(frozen = True)
class CacheMiss:
    evicted_count: int

@dataclass(frozen = True)
class CacheResourceTooBig:
    pass

CacheStatus = Union[CacheHit | CacheMiss | CacheResourceTooBig]

@dataclass(frozen = True, kw_only = True)
class BuiltMetrics:
    cache_hit_ratio: float
    byte_hit_ratio: float
    average_response_time_ms: float
    origin_server_traffic_bytes: int
    cache_evictions: int
    oversized_resource_requests: int
    average_cache_utilization: float

@dataclass
class Metrics:
    cache_hit_count: int = 0
    cache_hit_bytes: int = 0
    response_time_ms_total: int = 0

    cache_evictions: int = 0
    oversized_resource_requests: int = 0

    average_storage_utilization_total: int = 0
    
    request_count: int = 0
    request_bytes: int = 0    
    
    def update(
        self, 
        configuration: CacheConfiguration,
        resource: Resource,
        cache_status: CacheStatus,
        cache_usage_percentage: float
    ) -> None:
        self.average_storage_utilization_total += cache_usage_percentage
        match cache_status:
            case CacheHit():
                self.cache_hit_count += 1
                self.cache_hit_bytes += resource.size_bytes
                self.response_time_ms_total += configuration.hit_latency_ms
            case CacheMiss(evicted_count = evicted_count):
                self.response_time_ms_total += resource.latency_ms
                self.cache_evictions += evicted_count
            case CacheResourceTooBig():
                self.response_time_ms_total += resource.latency_ms
                self.oversized_resource_requests += 1
        self.request_count += 1
        self.request_bytes += resource.size_bytes

    def build(self) -> BuiltMetrics:
        return BuiltMetrics(
            cache_hit_ratio = self.cache_hit_count / self.request_count,
            byte_hit_ratio = self.cache_hit_bytes / self.request_bytes,
            average_response_time_ms = self.response_time_ms_total / self.request_count,
            origin_server_traffic_bytes = self.request_bytes - self.cache_hit_bytes,
            cache_evictions = self.cache_evictions,
            oversized_resource_requests = self.oversized_resource_requests,
            average_cache_utilization = self.average_storage_utilization_total / self.request_count
        )
    
    def render(self) -> list[str]:
        metrics = self.build()
        return [
            f"Cache-hit ratio:             {metrics.cache_hit_ratio:.2%}",
            f"Byte-hit ratio:              {metrics.byte_hit_ratio:.2%}",
            f"Average response time:       {metrics.average_response_time_ms:.2f} ms",
            f"Origin-server traffic:       {metrics.origin_server_traffic_bytes / 1024:.2f} KB",
            f"Cache evictions:             {metrics.cache_evictions}",
            f"Oversized resource requests: {metrics.oversized_resource_requests}",
            f"Average cache utilization:   {metrics.average_cache_utilization:.2%}"
        ]

@dataclass
class PerformanceMetrics:
    total: Metrics = field(default_factory = Metrics)
    clients: dict[str, Metrics] = field(default_factory = lambda: defaultdict(Metrics))
    
    def update(
        self, 
        client: str, 
        configuration: CacheConfiguration, 
        resource: Resource, 
        cache_status: CacheStatus,
        cache_usage_percentage: float
    ) -> None:
        self.total.update(configuration, resource, cache_status, cache_usage_percentage)
        self.clients[client].update(configuration, resource, cache_status, cache_usage_percentage)

    # Yulin: I'm a Java Programmer. I'm not really sure whether abusing __repr__ is a
    #        good idea or not. But I think it is good enough for this simulation.
    # Yulin: Anyways. Renamed to render() to avoid confusion with __repr__() in Python.
    def render(self) -> str:
        # Yulin: This is definitely the worse way to render the performance metrics,
        #        but it is good enough for this simulation and I'm tired to create
        #        a dedicated class to handle indentation and formatting.
        return f"{"\n".join(self.total.render())}\n" \
               f"Per-client metrics:\n  " + \
               "\n  ".join(
                   f"{client}:\n    {"\n    ".join(metrics.render())}"
                   for client, metrics in sorted(self.clients.items())
               )

@dataclass(frozen = False, kw_only = True)
class CacheSimulator(ABC):
    inputs: Inputs
    configuration: CacheConfiguration
    cached_size_bytes: int = 0

    @abstractmethod
    def on_request(self, resource: Resource) -> CacheStatus:
        # Yulin: I know, this is cheating -- How could you get the complete Resource before determine
        #        this is a cache hit or miss?  But this is a simulation, so we can cheat a little bit. :)
        #        The real-world practice might be define a CacheKey class to represent the cache key,
        #        and use it to determine cache hit or miss. Then, defining another function to update
        #        the cache state after the Resource arrives.
        #        
        #        Besides, I've reviewed the test points: All requests can be finished before the next
        #        request arrives, so we don't need to worry about the concurrency issue.
        pass

    def simulate(self) -> PerformanceMetrics:
        metrics = PerformanceMetrics()
        for request in self.inputs.requests:
            resource = Resource.resolve(request.location, self.inputs.resources)
            if resource.size_bytes > self.configuration.size_bytes:
                cache_status = CacheResourceTooBig()
            else:
                cache_status = self.on_request(resource)
            metrics.update(request.client, self.configuration, resource, cache_status, self.cached_size_bytes / self.configuration.size_bytes)
        return metrics

    def render(self) -> str:
        return  "== Cache configuration ==\n" \
               f"Hit latency: {self.configuration.hit_latency_ms} ms\n" \
               f"Cache size:  {self.configuration.size_bytes} bytes\n" \
                "\n" \
                "== Performance Metrics ==\n" \
               f"{self.simulate().render()}"

@dataclass(frozen = False, kw_only = True)
class FIFOCacheSimulator(CacheSimulator):
    cached_queue: list[Resource] = field(default_factory = list)
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_queue:
            return CacheHit()
        
        evicted_count = 0
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            self.cached_size_bytes -= self.cached_queue.pop(0).size_bytes
            evicted_count += 1
        
        self.cached_queue.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheMiss(evicted_count)

@dataclass(frozen = False, kw_only = True)
class LRUCacheSimulator(CacheSimulator):
    cached_queue: list[Resource] = field(default_factory = list)
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_queue:
            self.cached_queue.remove(resource)
            self.cached_queue.append(resource)
            return CacheHit()
        
        evicted_count = 0
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            self.cached_size_bytes -= self.cached_queue.pop(0).size_bytes
            evicted_count += 1
        
        self.cached_queue.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheMiss(evicted_count)

@dataclass(frozen = False, kw_only = True)
class LFUCacheSimulator(CacheSimulator):
    cached_resources: dict[Resource, int] = field(default_factory = dict) # Resource -> access count
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_resources:
            # Yulin: re-inserting the resource to the end of the dict
            #        maintains the order of last access and fulfills
            #        the requirement of LRU tie-breaking policy.
            self.cached_resources[resource] = self.cached_resources.pop(resource) + 1
            return CacheHit()
        
        evicted_count = 0
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            # Yulin: After reviewing CPython's implementation details and Python language spec,
            #        I'm sure to say this won't lead to un-reproducible results. Because dicts
            #        are ordered since Python 3.7, and the order of items() is guaranteed to be
            #        the same as the order of keys() and values().
            to_remove = min(self.cached_resources.items(), key = lambda item: item[1])[0]
            self.cached_size_bytes -= to_remove.size_bytes
            del self.cached_resources[to_remove]
            evicted_count += 1
        
        self.cached_resources[resource] = 1
        self.cached_size_bytes += resource.size_bytes
        return CacheMiss(evicted_count)

@dataclass(frozen = False, kw_only = True)
class AgingLFUCacheSimulator(CacheSimulator):
    decay_factor: float = 1 - 0.015
    legacy_bias: float = 1.4
    # Yulin: This is cheating: In real world cases, there is
    #        a better data structure here to store weights and
    #        cached_resources together, but it's too hard to
    #        implement it in Python because everything in Python
    #        is fixed by CPython and you can't make a difference.
    weights: dict[Resource, float] = field(default_factory = dict) # Resource -> request weight
    cached_resources: list[Resource] = field(default_factory = list)
    cached_size_bytes: int = 0

    def collect_victims(self, resource: Resource) -> list[Resource]:
        victims: list[Resource] = []

        free_space_bytes = self.configuration.size_bytes - self.cached_size_bytes
        for resident in sorted(self.cached_resources, key = lambda resident: self.weights[resident]):
            if free_space_bytes >= resource.size_bytes:
                break
            victims.append(resident)
            free_space_bytes += resident.size_bytes

        return victims

    def on_request(self, resource: Resource) -> CacheStatus:
        # Yulin: This is absolutely BAD as it takes O(n) to update all weight
        #        I believe probably I can introduce something like 'tick' and
        #        think of a mathmatic trick to eliminate updating unnecessary
        #        fields. I've been too busy with my GPS and EAP final project
        #        by now but I believe it will be implemented sooooooooooooon.
        for key in self.weights:
            self.weights[key] *= self.decay_factor

        # Yulin: This is also really BAD as we never drops key-values in weights,
        #        which might lead to potential memory leaks. However I don't
        #        have time to think of a smart strategy to cleanup unused
        #        key-values pairs, so it's here.
        weight = self.weights.get(resource, 0) + 1
        self.weights[resource] = weight

        if resource in self.cached_resources:
            return CacheHit()

        victims = self.collect_victims(resource)
        if victims and weight < sum(self.weights[v] for v in victims) * self.legacy_bias:
            # Yulin: A resource with too little weight should NOT be cached.
            return CacheMiss(0)
        for victim in victims:
            self.cached_size_bytes -= victim.size_bytes
            self.cached_resources.remove(victim)

        self.cached_resources.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheMiss(len(victims))

@dataclass(frozen = False, kw_only = True)
class MonkeyCacheSimulator(CacheSimulator):
    rng: Random = field(default_factory = lambda: Random(42))
    cached_queue: list[Resource] = field(default_factory = list)
    cached_size_bytes: int = 0

    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_queue:
            return CacheHit()

        evicted_count = 0
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            self.cached_size_bytes -= self.cached_queue.pop(self.rng.randint(0, len(self.cached_queue) - 1)).size_bytes
            evicted_count += 1

        self.cached_queue.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheMiss(evicted_count)

@dataclass(frozen = True, kw_only = True)
class RandomRequestGenerator:
    seed: int
    request_count: int
    entropy: float # 0 (repetitive on smaller set of resources) <= entropy <= 1 (little repetitive on all resources)
    novelty_preference: float # 0 (what you like is always what you like) <= novelty_preference <= 1 (we love novelty!)

    def generate(self, resources: list[Resource]) -> list[Request]:
        rng = Random()
        rng.seed(self.seed, version = 2) # Yulin: Python says locking version will generate reproducible results

        shuffled = list(resources)
        rng.shuffle(shuffled)
        requests: list[Request] = []
        for i in range(self.request_count):
            popular_index = rng.random() ** self.entropy
            time_index = self.novelty_preference * (i / self.request_count)

            index = (popular_index + time_index) % 1
            requests.append(Request(
                location=shuffled[min(int(index * len(shuffled)), len(shuffled) - 1)].location,
                client=f"client-{rng.randint(1, 10):02d}",
            ))

        return requests

def load_resources(file_name: str) -> list[Resource]:
    resources: list[Resource] = []
    with open(file_name, "r", encoding="UTF-8") as file:
        for row in csv.DictReader(file):
            resources.append(Resource(
                location=Location(host=row["host"], path=row["path"]),
                size_bytes=int(row["size_bytes"]),
                latency_ms=int(row["origin_latency_ms"]),
            ))
    return resources

def load_requests(file_name: str) -> list[Request]:
    requests: list[Request] = []
    with open(file_name, "r", encoding="UTF-8") as file:
        for row in csv.DictReader(file):
            requests.append(Request(
                location=Location(host=row["host"], path=row["path"]),
                client=row["client_id"],
            ))
    return requests

def parse_capacity(text: str) -> int:
    units = {
        "B": 1,
        "KB": 1_024,
        "MB": 1_024 ** 2,
        "GB": 1_024 ** 3,
    }
    normalized = text.strip().upper()
    for unit, convertion in sorted(units.items(), key = lambda item: len(item[0]), reverse = True):
        if normalized.endswith(unit):
            return int(float(normalized[: -len(unit)]) * convertion)
    return int(normalized)


if __name__ == "__main__":
    policies: dict[str, type[CacheSimulator]] = {
        "FIFO": FIFOCacheSimulator,
        "LRU": LRUCacheSimulator,
        "LFU": LFUCacheSimulator,
        "RANDOM": MonkeyCacheSimulator,
        "AGINGLFU": AgingLFUCacheSimulator
    }

    parser = argparse.ArgumentParser(description = "Run a cache replacement policy against a request trace.")
    parser.add_argument("--trace", "-t", required = True, help = "Request trace CSV file.")
    parser.add_argument("--capacity", "-c", required = True, type = parse_capacity, help = "Cache capacity, e.g. 5MB, 512KB, or a raw byte count.")
    parser.add_argument("--policy", "-p", required = True, type = str.upper, choices = tuple(policies), help = "Cache replacement policy.")
    parser.add_argument("--resources", default = "resources.csv", help = "Resource catalog CSV file (Default: resources.csv).")
    parser.add_argument("--hit-latency", default = 5, type = int, help = "Hit Latency in milliseconds (Default: 5).")

    args = parser.parse_args()
    cache = policies[args.policy](
        inputs = Inputs(
            resources = load_resources(args.resources),
            requests = load_requests(args.trace),
        ),
        configuration = CacheConfiguration(
            hit_latency_ms = args.hit_latency,
            size_bytes = args.capacity,
        ),
    )
    print(cache.render())
