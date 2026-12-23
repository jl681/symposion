"""Preview identities and recall schemas offline without generating a historical answer."""

from symposion.agent.dialogue import build_request
from symposion.domain.profile import EPICTETUS_PROFILE, EPICURUS_PROFILE, MILL_PROFILE
from symposion.agent.state import State


def main():
    state = State("Can a perfectly virtuous person be happy despite lifelong suffering?")
    for profile in (MILL_PROFILE, EPICTETUS_PROFILE, EPICURUS_PROFILE):
        request = build_request(state, "preview", agentic=True, can_recall=True, profile=profile)
        tools = {tool["function"]["name"]: tool["function"] for tool in request["tools"]}
        properties = tools["recall_memory"]["parameters"]["properties"]
        print(request["messages"][0]["content"].splitlines()[0])
        print("Recall subjects:", ", ".join(properties["subject"]["enum"]))


if __name__ == "__main__":
    main()
