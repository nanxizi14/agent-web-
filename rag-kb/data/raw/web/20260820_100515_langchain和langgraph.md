# langchain和langgraph

> 来源：联网搜索自动入库（2026-08-20T10:05:15）

## 答案

LangChain 和 LangGraph 是 LangChain 团队推出的两个开源框架，用于构建大语言模型（LLM）应用。它们互补而非替代：LangChain 擅长线性、顺序的工作流，而 LangGraph 则专注于状态化、多路径的复杂图结构工作流。

### 核心区别
- **工作流结构**：LangChain 采用链式（Chain）结构，本质上是**有向无环图（DAG）**，任务按固定顺序执行 [3][4]。LangGraph 采用**图（Graph）**结构，支持循环、分支、回退和反馈机制，节点可被多次访问 [1][2]。
- **状态管理**：LangChain 通过内置模块隐式处理状态，复杂多步场景下的状态追踪有限 [2][4]。LangGraph 提供**显式状态控制**，状态是一个可修改的 TypedDict 对象，所有节点均可访问和更新，适合长上下文和多智能体交互 [1][4]。
- **灵活性与复杂度**：LangChain 简单易用，适合快速原型和简单管道 [2]。LangGraph 更复杂，需要精心规划，但能处理循环、重试、多智能体协调等高级逻辑 [1][2]。
- **适用场景**：LangChain 适合**顺序任务**，如文本翻译、文档处理、RAG（检索增强生成）等 [5]。LangGraph 适合**复杂交互系统**，如多轮对话、虚拟助手、多智能体协作、需要自适应决策的应用 [3][5]。

### 组件对比
- **LangChain**：核心组件包括 Chain（链）、Agent（智能体）、Tool（工具）、Prompt（提示词）。链是预定义的线性流程，Agent 可动态决策 [1]。
- **LangGraph**：核心组件包括 Node（节点，表示步骤如LLM调用、API执行）、Edge（边，定义信息流向）、Conditional Edge（条件边，根据条件分支）、State（状态，全局可访问）[1][4]。

### 选择建议
- **选 LangChain**：如果你的应用是**明确步骤的线性流程**，每个请求独立，无需维护跨步骤状态，例如“检索→摘要→回答” [4][5]。
- **选 LangGraph**：如果你的应用需要**多轮上下文、循环逻辑、多智能体协作**，或面临复杂条件分支和重试需求，例如构建一个能处理多种请求的虚拟助手 [2][3][5]。

两者可结合使用：LangGraph 构建在 LangChain 之上，你可先用 LangChain 的组件快速搭建，再在需要复杂状态管理时升级到 LangGraph [5]。

## 检索来源

1. [专业场景建议：用LangChain还LangGraph？](https://zhuanlan.zhihu.com/p/28852751523) — Graph（图）是一种灵活的工作流组织方式，支持调用 LLM、工具、外部数据源、过程式代码等。LangGraph 还支持循环图（Cyclical Graph），即可以创建循环和反馈机制，使得某些节点能够被多次访问。
   Node（节点）表示工作流中的步骤，例如 LLM 查询、API 调用或工具执行。
   Edge（边）和 Conditional Edge（条件边）：边用于连接节点，定义信息流向
2. [LangChain vs LangGraph: Compare Features & Use Cases](https://www.truefoundry.com/blog/langchain-vs-langgraph) — Ease of Use

 LangChain: Simple and developer-friendly, making it ideal for rapid prototyping and quick setup.
 LangGraph: More complex due to its graph-based architecture, requiring careful planning 
3. [LangChain vs LangGraph: A Tale of Two Frameworks](https://www.youtube.com/watch?v=qAF1NjEVHhY) — Let's start with the primary focus. Now the Primary focus of LangGraph Is to create and manage what is known as multi agent systems and workflows. The focus of LangChain is to provide an abstraction l
4. [⚙️LangChain vs. LangGraph: A Comparative Analysis](https://medium.com/@tahirbalarabe2/%EF%B8%8Flangchain-vs-langgraph-a-comparative-analysis-ce7749a80d9c) — Sitemap

Open in app

Sign up

Sign in

, where tasks are executed in a specific order. This works well for processes like retrieve → summarize → answer. LangGraph uses a graph structure that allows f
5. [LangChain vs LangGraph: A Developer's Guide to Choosing Your AI Frameworks
 - Milvus Blog](https://milvus.io/zh/blog/langchain-vs-langgraph.md) — Two of the most popular options today are LangChain and LangGraph — both open source and created by the LangChain team. LangChain focuses on component orchestration and workflow automation, making it 