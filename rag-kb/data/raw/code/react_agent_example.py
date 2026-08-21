"""一个最小可运行的 ReAct 风格 Agent 循环示例（仅演示结构，不依赖外部 API）。"""


def reason(question: str) -> str:
    """模拟推理步：根据问题生成 Thought 与下一步 Action。"""
    if "天气" in question:
        return "Thought: 需要查询实时天气。Action: search(weather)"
    return "Thought: 问题可直接回答。Action: finish(answer)"


def act(action: str) -> str:
    """模拟行动步：执行工具并返回 Observation。"""
    if action.startswith("search"):
        return "Observation: 北京今天晴，25 度。"
    return "Observation: 已生成最终回答。"


def react_loop(question: str, max_steps: int = 3):
    """ReAct 主循环：推理 -> 行动 -> 观察，直到 finish。"""
    trajectory = []
    for step in range(max_steps):
        thought_action = reason(question)
        trajectory.append(thought_action)
        action = thought_action.split("Action:")[-1].strip()
        obs = act(action)
        trajectory.append(obs)
        if action.startswith("finish"):
            break
    return "\n".join(trajectory)


if __name__ == "__main__":
    print(react_loop("北京天气怎么样？"))
