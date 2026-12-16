"""
AgentOps Platform — Kahn's Algorithm Workflow DAG Scheduler.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: ADR-08 Workflow DAG Orchestration & Topological Scheduling

Implements Kahn's algorithm for topological sorting, cyclic dependency detection,
and parallel stage execution scheduling.
"""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Dict, List, Optional, Set


class NodeStatus(StrEnum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


class CyclicDependencyDetectedError(Exception):
    """Raised when a circular dependency is detected in the DAG."""
    pass


@dataclass
class DAGNode:
    node_id: str
    action: str
    params: Dict[str, Any] = field(default_factory=dict)
    dependencies: Set[str] = field(default_factory=set)
    status: NodeStatus = NodeStatus.PENDING
    result: Optional[Any] = None
    error: Optional[str] = None


class WorkflowDAG:
    """
    Direct Acyclic Graph workflow validator and topological scheduler.
    """

    def __init__(self) -> None:
        self.nodes: Dict[str, DAGNode] = {}

    def add_node(self, node: DAGNode) -> None:
        self.nodes[node.node_id] = node

    def validate_and_sort(self) -> List[List[str]]:
        """
        Validate DAG with Kahn's algorithm and partition into parallel execution stages.
        Raises CyclicDependencyDetectedError if cycles exist.
        """
        in_degree: Dict[str, int] = {node_id: 0 for node_id in self.nodes}
        graph: Dict[str, List[str]] = defaultdict(list)

        # Build adjacency graph
        for node_id, node in self.nodes.items():
            for dep in node.dependencies:
                if dep not in self.nodes:
                    raise ValueError(f"Node '{node_id}' depends on non-existent node '{dep}'.")
                graph[dep].append(node_id)
                in_degree[node_id] += 1

        # Kahn's algorithm: queue of nodes with in-degree 0
        queue = deque([node_id for node_id, deg in in_degree.items() if deg == 0])
        stages: List[List[str]] = []
        visited_count = 0

        while queue:
            current_stage = list(queue)
            queue.clear()
            stages.append(current_stage)

            next_nodes = []
            for u in current_stage:
                visited_count += 1
                for v in graph[u]:
                    in_degree[v] -= 1
                    if in_degree[v] == 0:
                        next_nodes.append(v)
            queue.extend(next_nodes)

        if visited_count != len(self.nodes):
            unvisited = [n for n, deg in in_degree.items() if deg > 0]
            raise CyclicDependencyDetectedError(
                f"CYCLIC_DEPENDENCY_DETECTED: Circular dependency detected involving nodes: {unvisited}"
            )

        return stages

    def get_ready_nodes(self) -> List[DAGNode]:
        """Return nodes whose dependencies are all COMPLETED and are currently PENDING."""
        ready: List[DAGNode] = []
        for node in self.nodes.values():
            if node.status == NodeStatus.PENDING:
                all_deps_met = all(
                    self.nodes[dep].status == NodeStatus.COMPLETED
                    for dep in node.dependencies
                )
                if all_deps_met:
                    ready.append(node)
        return ready
