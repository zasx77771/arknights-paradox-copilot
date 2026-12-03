"""arktools —— 明日方舟「查漏补缺」工具包。

本包按分层组织：
- config：配置加载与校验
- prts：作业站 HTTP 客户端、关卡字典、作业检索
- domain：纯领域模型与纯函数（可离线单测）
- maa：MaaCore 运行封装（后续任务）
- jobs：编排（后续任务）
"""

__all__ = ["config"]
