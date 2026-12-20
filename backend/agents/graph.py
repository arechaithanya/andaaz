"""One private state per recording. Only constant routing messages enter SDK traces."""
import asyncio

from strands.multiagent import GraphBuilder
from strands.multiagent.base import MultiAgentBase, MultiAgentResult, Status


class Stage(MultiAgentBase):
    def __init__(self, run):
        super().__init__()
        self.run = run

    async def invoke_async(self, *args, **kwargs):
        try:
            await asyncio.to_thread(self.run)
        except Exception:
            # Do not pass model response bodies or SDK errors into graph logs.
            return MultiAgentResult(status=Status.FAILED)
        return MultiAgentResult(status=Status.COMPLETED)


def execute(job):
    graph = GraphBuilder()
    graph.set_max_node_executions(5)
    graph.set_execution_timeout(600)
    stages = [job.transcript]
    if job.frames:
        stages.append(job.visual)
    stages.extend([job.extract, job.validate, job.refine])
    previous = None
    for stage in stages:
        name = stage.__name__
        graph.add_node(Stage(stage), name)
        if previous:
            graph.add_edge(previous, name)
        previous = name
    graph.set_entry_point("transcript")
    result = graph.build()("Analyze recording")
    if result.status != Status.COMPLETED or job.result is None:
        raise RuntimeError("Incomplete recipe analysis")
    return job.result
