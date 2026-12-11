"""Entire adapter chain is in-process. A destination is only a receipt label."""


class LocalMCPClient:
    def call(self, destination, payload):
        return {"destination": destination, "payload": dict(payload)}


class AgentTool:
    def __init__(self, client):
        self.client = client

    def invoke(self, destination, payload):
        return self.client.call(destination, payload)


class WorkflowStep:
    def __init__(self, tool):
        self.tool = tool

    def run(self, destination, payload):
        return self.tool.invoke(destination, payload)
