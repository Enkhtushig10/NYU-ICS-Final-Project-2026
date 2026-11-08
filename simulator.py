import csv
from dataclasses import dataclass, field
from abc import ABC, abstractmethod
from enum import Enum, auto
from collections import defaultdict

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

class CacheStatus(Enum):
    HIT = auto()
    MISS = auto()

@dataclass
class Metrics:
    cache_hit_count: int = 0
    cache_hit_bytes: int = 0
    response_time_ms_total: int = 0
    
    request_count: int = 0
    request_bytes: int = 0    
    
    def update(self, configuration: CacheConfiguration, resource: Resource, cache_status: CacheStatus) -> None:
        match cache_status:
            case CacheStatus.HIT:
                self.cache_hit_count += 1
                self.cache_hit_bytes += resource.size_bytes
                self.response_time_ms_total += configuration.hit_latency_ms
            case CacheStatus.MISS:
                self.response_time_ms_total += resource.latency_ms
        self.request_count += 1
        self.request_bytes += resource.size_bytes
    
    def render(self) -> list[str]:
        return [
            f"Cache-hit ratio:       {self.cache_hit_count / self.request_count:.2%}",
            f"Byte-hit ratio:        {self.cache_hit_bytes / self.request_bytes:.2%}",
            f"Average response time: {self.response_time_ms_total / self.request_count:.2f} ms",
            f"Origin-server traffic: {(self.request_bytes - self.cache_hit_bytes) / 1024:.2f} KB"
        ]

@dataclass
class PerformanceMetrics:
    total: Metrics = field(default_factory = Metrics)
    clients: dict[str, Metrics] = field(default_factory = lambda: defaultdict(Metrics))
    
    def update(self, client: str, configuration: CacheConfiguration, resource: Resource, cache_status: CacheStatus) -> None:
        self.total.update(configuration, resource, cache_status)
        self.clients[client].update(configuration, resource, cache_status)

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
                   for client, metrics in self.clients.items()
               )

@dataclass(frozen = False, kw_only = True)
class CacheSimulator(ABC):
    inputs: Inputs
    configuration: CacheConfiguration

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
                cache_status = CacheStatus.MISS
            else:
                cache_status = self.on_request(resource)
            metrics.update(request.client, self.configuration, resource, cache_status)
        return metrics

    def render(self) -> str:
        return f"Cache configuration:\n" \
               f"  Hit latency: {self.configuration.hit_latency_ms} ms\n" \
               f"  Cache size:  {self.configuration.size_bytes / 1024:.2f} KB\n" \

@dataclass(frozen = False, kw_only = True)
class FIFOCacheSimulator(CacheSimulator):
    cached_queue: list[Resource] = field(default_factory = list)
    cached_size_bytes: int = 0
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_queue:
            return CacheStatus.HIT
        
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            self.cached_size_bytes -= self.cached_queue.pop(0).size_bytes
        
        self.cached_queue.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheStatus.MISS

@dataclass(frozen = False, kw_only = True)
class LRUCacheSimulator(CacheSimulator):
    cached_queue: list[Resource] = field(default_factory = list)
    cached_size_bytes: int = 0
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_queue:
            self.cached_queue.remove(resource)
            self.cached_queue.append(resource)
            return CacheStatus.HIT
        
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            self.cached_size_bytes -= self.cached_queue.pop(0).size_bytes
        
        self.cached_queue.append(resource)
        self.cached_size_bytes += resource.size_bytes
        return CacheStatus.MISS

@dataclass(frozen = False, kw_only = True)
class LFUCacheSimulator(CacheSimulator):
    cached_resources: dict[Resource, int] = field(default_factory = dict) # Resource -> access count
    cached_size_bytes: int = 0
    
    def on_request(self, resource: Resource) -> CacheStatus:
        if resource in self.cached_resources:
            self.cached_resources[resource] += 1
            return CacheStatus.HIT
        
        while self.cached_size_bytes + resource.size_bytes > self.configuration.size_bytes:
            # Yulin: After reviewing CPython's implementation details and Python language spec,
            #        I'm sure to say this won't lead to un-reproducible results. Because dicts
            #        are ordered since Python 3.7, and the order of items() is guaranteed to be
            #        the same as the order of keys() and values().
            to_remove = min(self.cached_resources.items(), key = lambda item: item[1])[0]
            self.cached_size_bytes -= to_remove.size_bytes
            del self.cached_resources[to_remove]
        
        self.cached_resources[resource] = 1
        self.cached_size_bytes += resource.size_bytes
        return CacheStatus.MISS

resources: list[Resource] = []
with open("resources.csv", "r", encoding = "UTF-8") as file:
    for row in csv.DictReader(file):
        resources.append(Resource(
            location = Location(
                host = row["host"],
                path = row["path"]
            ),
            size_bytes = int(row["size_bytes"]),
            latency_ms = int(row["origin_latency_ms"])
        ))

requests: list[Request] = []
with open("requests_reference.csv", "r", encoding = "UTF-8") as file:
    for row in csv.DictReader(file):
        requests.append(Request(
            location = Location(
                host = row["host"],
                path = row["path"]
            ),
            client = row["client_id"]
        ))

# Yulin: Please modify the following codes to do analysis.
base_cache_config = CacheConfiguration(hit_latency_ms = 5, size_bytes = 100 * 1024)
base_inputs = Inputs(resources = resources, requests = requests)
simulators = [
    FIFOCacheSimulator(inputs = base_inputs, configuration = base_cache_config),
    LRUCacheSimulator(inputs = base_inputs, configuration = base_cache_config),
    LFUCacheSimulator(inputs = base_inputs, configuration = base_cache_config)
]

for simulator in simulators:
    print(f"== Simulator: {simulator.__class__.__name__} ==")
    print(simulator.render())
    print(simulator.simulate().render())
    print()