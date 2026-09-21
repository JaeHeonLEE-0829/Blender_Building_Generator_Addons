"""DAG scheduling and domain-specific dirty propagation."""
import heapq


class DependencyGraph:
    def __init__(self, dependencies,priority=None):
        self.priority=priority or {}
        self.parents = {k: set(v) for k, v in dependencies.items()}
        self.children = {k: set() for k in dependencies}
        for node, parents in self.parents.items():
            for parent in parents:
                if parent not in self.parents:
                    raise ValueError(f'Unknown dependency: {parent}')
                self.children[parent].add(node)
        self.order = self._sort()

    def _sort(self):
        counts = {k: len(v) for k, v in self.parents.items()}
        ready = [(self.priority.get(k,0),k) for k, n in counts.items() if not n]
        heapq.heapify(ready)
        order = []
        while ready:
            _,node = heapq.heappop(ready)
            order.append(node)
            for child in sorted(self.children[node]):
                counts[child] -= 1
                if counts[child] == 0:
                    heapq.heappush(ready, (self.priority.get(child,0),child))
        if len(order) != len(counts):
            raise ValueError('Dependency cycle')
        return tuple(order)

    def affected(self, nodes):
        result, pending = set(), list(nodes)
        while pending:
            node = pending.pop()
            if node not in self.parents:
                raise ValueError(f'Unknown node: {node}')
            if node not in result:
                result.add(node)
                pending.extend(self.children[node])
        return tuple(n for n in self.order if n in result)

    def dirty(self, stages, roots, domains):
        for node in self.affected(roots):
            stage = stages[node]
            stage['dirty_domains'] = sorted(set(stage.get('dirty_domains', [])) | set(domains))
            if stage['state'] != 'LOCKED':
                stage['state'] = 'DIRTY'
