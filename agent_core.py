# -*- coding: utf-8 -*-
"""
agent_core.py — 意图网络智能体内核

架构与组织改编自 HuggingFace smolagents（Apache License 2.0，
https://github.com/huggingface/smolagents ，其 README 亦鼓励取用所需部分进行改造）
的 MultiStepAgent / ToolCallingAgent 设计：
  - 多步 ReAct 循环：模型思考 -> 发起工具调用 -> 执行 -> 观察结果写回记忆 -> 再思考，
    直到模型调用 final_answer 工具或达到最大步数；
  - AgentMemory 按 ActionStep 保存每步的工具调用与观察；
  - 工具执行出错不中断循环，而是把 Error 作为观察反馈给模型自行纠正。
本项目的改动：去掉 CodeAgent、Hub、LiteLLM 等依赖与代码执行能力（只保留更可控的
ToolCallingAgent 形态）；模型层换成本项目的 OpenAI 兼容接口（llm_config.json）；
工具换成本实验系统的网络工具集。仅使用 Python 标准库。
"""
import json


class Tool:
    """一个可被智能体调用的工具：名称、说明、入参 JSON Schema、执行函数。"""

    def __init__(self, name, description, inputs_schema, func):
        self.name = name
        self.description = description
        self.inputs = inputs_schema
        self.func = func

    def spec(self):
        return {"type": "function",
                "function": {"name": self.name, "description": self.description,
                             "parameters": self.inputs}}

    def __call__(self, args):
        return self.func(args or {})


class ActionStep:
    """一步：模型的一次思考 + 若干工具调用 + 对应的观察结果。"""

    def __init__(self, step_number):
        self.step_number = step_number
        self.thought = ""
        self.tool_calls = []      # [{"name":..., "args":{...}}]
        self.observations = []    # 与 tool_calls 一一对应的观察字符串
        self.error = None


class AgentMemory:
    """智能体记忆：保存全部 ActionStep，并能还原成对话消息供下一轮推理。"""

    def __init__(self):
        self.steps = []

    def add(self, step):
        self.steps.append(step)

    def to_messages(self):
        msgs = []
        for st in self.steps:
            if not st.tool_calls:
                continue
            calls = []
            for i, c in enumerate(st.tool_calls):
                calls.append({"id": f"call_{st.step_number}_{i}", "type": "function",
                              "function": {"name": c["name"],
                                           "arguments": json.dumps(c["args"], ensure_ascii=False)}})
            msgs.append({"role": "assistant", "content": st.thought or "", "tool_calls": calls})
            for i, obs in enumerate(st.observations):
                msgs.append({"role": "tool", "tool_call_id": f"call_{st.step_number}_{i}",
                             "content": obs})
        return msgs


FINAL_ANSWER_TOOL = Tool(
    "final_answer", "任务完成时调用它给出最终答复",
    {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]},
    None)


class ToolCallingAgent:
    """多步工具调用智能体（改编自 smolagents 的 ToolCallingAgent）。"""

    def __init__(self, tools, model_call, system_prompt, max_steps=10, final_answer_check=None):
        self.tools = {t.name: t for t in tools}
        self.tools["final_answer"] = FINAL_ANSWER_TOOL
        self.model_call = model_call        # fn(messages, tool_specs) -> 模型返回的 message dict
        self.system_prompt = system_prompt
        self.max_steps = max_steps
        self.final_answer_check = final_answer_check
        self.memory = AgentMemory()

    def run(self, task, on_step=None):
        final = None
        trace = []
        for n in range(1, self.max_steps + 1):
            step = ActionStep(n)
            messages = [{"role": "system", "content": self.system_prompt},
                        {"role": "user", "content": task}] + self.memory.to_messages()
            msg = self.model_call(messages, [t.spec() for t in self.tools.values()])
            step.thought = msg.get("content") or ""
            calls = msg.get("tool_calls") or []
            if not calls and self.final_answer_check:
                calls = [{"function": {"name": "final_answer", "arguments": json.dumps({"answer": step.thought}, ensure_ascii=False)}}]
            if not calls:                    # 模型直接以文字收尾
                final = step.thought
                self.memory.add(step)
                entry = {"step": step.step_number, "thought": step.thought, "error": step.error, "calls": []}
                trace.append(entry)
                if on_step:
                    on_step(entry)
                break
            for tc in calls:
                name = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except Exception:
                    args = {}
                step.tool_calls.append({"name": name, "args": args})
                if name == "final_answer":
                    gate = self.final_answer_check(args.get("answer", "")) if self.final_answer_check else {"allowed": True}
                    if not gate["allowed"]:
                        step.observations.append(json.dumps(gate, ensure_ascii=False))
                        continue
                    final = args.get("answer", "")
                    step.observations.append("（已提交最终答复）")
                    continue
                tool = self.tools.get(name)
                if tool is None:
                    step.observations.append(f"Error: 未知工具 {name}")
                    continue
                try:
                    out = tool(args)
                    step.observations.append(json.dumps(out, ensure_ascii=False))
                except Exception as e:       # 出错作为观察反馈，智能体可自行纠正（smolagents 的做法）
                    step.error = str(e)
                    step.observations.append(f"Error: {e}")
            self.memory.add(step)
            entry = {"step": step.step_number, "thought": step.thought, "error": step.error, "calls": []}
            for i, c in enumerate(step.tool_calls):
                obs = step.observations[i] if i < len(step.observations) else ""
                entry["calls"].append({"tool": c["name"], "args": c["args"], "observation": obs[:300]})
            trace.append(entry)
            if on_step:
                on_step(entry)
            if final is not None:
                break
        return {"answer": final if final is not None else "（已达到最大步数，任务未完全完成）",
                "trace": trace, "steps": len(self.memory.steps)}
