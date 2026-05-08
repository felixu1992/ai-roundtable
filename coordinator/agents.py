"""Agent Registry — 可注册多种 AI Agent，支持 session 保持"""

import asyncio
import json
import uuid
from pathlib import Path


# ── Agent Config ────────────────────────────────────────────────

class AgentConfig:
    """描述一个 AI Agent 的 CLI 调用方式和能力"""

    def __init__(self, name, display_name, role_focus, cli_binary,
                 new_cmd=None, resume_cmd=None, stream_cmd=None,
                 session_mode="flag", session_flag="",
                 output_format="text", sandbox_args=None,
                 read_only_args=None):
        self.name = name            # "claude", "codex", etc.
        self.display_name = display_name  # "Claude", "Codex"
        self.role_focus = role_focus  # "架构设计、安全性..."
        self.cli_binary = cli_binary  # "claude", "codex"
        self.new_cmd = new_cmd or []  # command for new session
        self.resume_cmd = resume_cmd or []  # command for resuming session
        self.stream_cmd = stream_cmd or []  # command for streaming output
        self.session_mode = session_mode  # "flag" | "resume_subcommand" | "none"
        self.session_flag = session_flag  # "--session-id" for flag mode
        self.output_format = output_format  # "text" | "json" | "jsonl"
        self.sandbox_args = sandbox_args or []
        self.read_only_args = read_only_args or []


# ── Built-in Agent Definitions ──────────────────────────────────

BUILTIN_AGENTS = {
    "claude": AgentConfig(
        name="claude",
        display_name="Claude",
        role_focus="架构设计、安全性、风险评估、长期维护性",
        cli_binary="claude",
        new_cmd=["claude", "-p", "--permission-mode", "plan"],
        resume_cmd=["claude", "-p", "--permission-mode", "plan"],
        stream_cmd=["claude", "-p", "--permission-mode", "plan"],
        session_mode="flag",
        session_flag="--session-id",
        output_format="json",
        read_only_args=["--permission-mode", "plan"],
    ),
    "codex": AgentConfig(
        name="codex",
        display_name="Codex",
        role_focus="工程实现、性能、测试、代码结构",
        cli_binary="codex",
        new_cmd=["codex", "exec", "--sandbox", "read-only"],
        resume_cmd=["codex", "exec", "resume"],
        stream_cmd=["codex", "exec", "--sandbox", "read-only", "--json"],
        session_mode="resume_subcommand",
        session_flag="",
        output_format="jsonl",
        sandbox_args=["--sandbox", "read-only"],
        read_only_args=["--sandbox", "read-only"],
    ),
}


# ── Agent Session ───────────────────────────────────────────────

class AgentSession:
    """一个 agent 在一次讨论中的会话状态"""

    def __init__(self, agent_config, cwd=None):
        self.config = agent_config
        self.cwd = cwd
        self.session_id = str(uuid.uuid4())
        self.is_first_call = True
        self._codex_session_id = None  # Codex specific: captured from exec output

    def _build_new_cmd(self):
        """构建新 session 命令"""
        cmd = list(self.config.new_cmd)
        if self.config.session_mode == "flag" and self.config.session_flag:
            cmd.extend([self.config.session_flag, self.session_id])
        return cmd

    def _build_resume_cmd(self):
        """构建恢复 session 命令"""
        if self.config.session_mode == "flag":
            # Claude style: same command + session flag
            cmd = list(self.config.resume_cmd)
            cmd.extend([self.config.session_flag, self.session_id])
            return cmd
        elif self.config.session_mode == "resume_subcommand":
            # Codex style: codex exec resume <session_id>
            cmd = list(self.config.resume_cmd)
            if self._codex_session_id:
                cmd.append(self._codex_session_id)
            return cmd
        else:
            # No session support, use new command each time
            return list(self.config.new_cmd)

    def _build_stream_cmd(self):
        """构建流式输出命令"""
        cmd = list(self.config.stream_cmd)
        if self.config.session_mode == "flag" and self.config.session_flag:
            cmd.extend([self.config.session_flag, self.session_id])
        return cmd

    def _build_stream_resume_cmd(self):
        """构建流式恢复命令"""
        if self.config.session_mode == "flag":
            cmd = list(self.config.stream_cmd)
            cmd.extend([self.config.session_flag, self.session_id])
            return cmd
        elif self.config.session_mode == "resume_subcommand":
            # Codex: use resume command with --json for streaming
            cmd = list(self.config.resume_cmd)
            cmd.append("--json")
            if self._codex_session_id:
                cmd.append(self._codex_session_id)
            return cmd
        else:
            return list(self.config.stream_cmd)

    async def call(self, prompt, on_chunk=None):
        """调用 agent，自动处理 session 创建/恢复"""
        if on_chunk:
            return await self._call_streaming(prompt, on_chunk)
        return await self._call_blocking(prompt)

    async def _call_blocking(self, prompt):
        """非流式调用"""
        if self.is_first_call:
            cmd = self._build_new_cmd()
        else:
            cmd = self._build_resume_cmd()

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self.cwd,
        )
        stdout, stderr = await asyncio.wait_for(
            proc.communicate(input=prompt.encode()), timeout=300
        )
        if proc.returncode != 0:
            raise RuntimeError("%s CLI error: %s" % (self.config.display_name, stderr.decode()))

        output = stdout.decode()
        self.is_first_call = False

        # Try to capture Codex session_id from output
        self._try_capture_codex_session(output)

        return self._parse_output(output)

    async def _call_streaming(self, prompt, on_chunk):
        """流式调用"""
        if self.is_first_call:
            cmd = self._build_stream_cmd()
        else:
            cmd = self._build_stream_resume_cmd()

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self.cwd,
        )
        proc.stdin.write(prompt.encode())
        await proc.stdin.drain()
        proc.stdin.close()

        if self.config.output_format == "jsonl":
            result = await self._stream_jsonl(proc, on_chunk)
        else:
            result = await self._stream_text(proc, on_chunk)

        self.is_first_call = False
        return result

    async def _stream_text(self, proc, on_chunk):
        """流式读取纯文本输出"""
        full_output = []
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            decoded = line.decode()
            full_output.append(decoded)
            if on_chunk:
                on_chunk(decoded)
        await proc.wait()
        return "".join(full_output)

    async def _stream_jsonl(self, proc, on_chunk):
        """流式读取 JSONL 输出（Codex 格式），提取文本"""
        full_output = []
        last_msg = ""
        while True:
            line = await proc.stdout.readline()
            if not line:
                break
            decoded = line.decode()
            full_output.append(decoded)
            stripped = decoded.strip()
            if not stripped:
                continue

            # Try to capture session_id
            self._try_capture_codex_session(decoded)

            try:
                event = json.loads(stripped)
                if not isinstance(event, dict):
                    continue

                etype = event.get("type", "")

                # Format: {"type":"item.completed","item":{"type":"agent_message","text":"..."}}
                if etype == "item.completed":
                    item = event.get("item", {})
                    if isinstance(item, dict) and item.get("type") == "agent_message":
                        text = item.get("text", "")
                        if text:
                            last_msg = text
                            if on_chunk:
                                on_chunk(text + "\n")

                # Format: {"type":"message","role":"assistant","content":[{"type":"text","text":"..."}]}
                elif etype == "message" and event.get("role") == "assistant":
                    for block in event.get("content", []):
                        if isinstance(block, dict) and block.get("type") == "text":
                            text = block["text"]
                            last_msg = text
                            if on_chunk:
                                on_chunk(text + "\n")

            except json.JSONDecodeError:
                if on_chunk:
                    on_chunk(decoded)
        await proc.wait()
        return last_msg or "".join(full_output)

    def _parse_output(self, output):
        """解析 agent 输出"""
        output = output.strip()
        if self.config.output_format == "json":
            try:
                data = json.loads(output)
                return data.get("result", output)
            except json.JSONDecodeError:
                return output
        elif self.config.output_format == "jsonl":
            return self._parse_jsonl(output)
        return output

    def _parse_jsonl(self, output):
        """解析 Codex JSONL 输出"""
        lines = output.split("\n")
        last_msg = ""
        for line in lines:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if not isinstance(event, dict):
                    continue
                etype = event.get("type", "")
                if etype == "item.completed":
                    item = event.get("item", {})
                    if isinstance(item, dict) and item.get("type") == "agent_message":
                        text = item.get("text", "")
                        if text:
                            last_msg = text
                elif etype == "message" and event.get("role") == "assistant":
                    for block in event.get("content", []):
                        if isinstance(block, dict) and block.get("type") == "text":
                            last_msg = block["text"]
            except json.JSONDecodeError:
                continue
        return last_msg or output

    def _try_capture_codex_session(self, output):
        """尝试从 Codex 输出中捕获 session_id"""
        if self.config.name != "codex" or self._codex_session_id:
            return
        # Codex JSONL 中可能包含 session_id 字段
        try:
            for line in output.split("\n"):
                line = line.strip()
                if not line:
                    continue
                event = json.loads(line)
                if isinstance(event, dict) and "session_id" in event:
                    self._codex_session_id = event["session_id"]
                    return
        except (json.JSONDecodeError, AttributeError):
            pass


# ── Agent Registry ──────────────────────────────────────────────

class AgentRegistry:
    """管理可用的 agent 类型"""

    def __init__(self):
        self._agents = {}
        for name, config in BUILTIN_AGENTS.items():
            self._agents[name] = config

    def register(self, config):
        """注册一个新的 agent 类型"""
        self._agents[config.name] = config

    def get(self, name):
        """获取 agent 配置"""
        return self._agents.get(name)

    def list_agents(self):
        """列出所有已注册的 agent"""
        return list(self._agents.keys())

    def agent_info(self, name):
        """获取 agent 信息（用于 API 返回）"""
        config = self._agents.get(name)
        if not config:
            return None
        return {
            "name": config.name,
            "display_name": config.display_name,
            "role_focus": config.role_focus,
            "supports_session": config.session_mode != "none",
        }

    def all_info(self):
        """获取所有 agent 信息"""
        return [self.agent_info(name) for name in self._agents]

    def create_session(self, name, cwd=None):
        """为一个 agent 创建会话"""
        config = self._agents.get(name)
        if not config:
            raise ValueError("Unknown agent: %s" % name)
        return AgentSession(config, cwd=cwd)


# ── Discussion Presets ──────────────────────────────────────────

PRESETS = {
    "default": {
        "name": "默认讨论",
        "description": "Codex（工程实现）+ Claude（架构设计）双 AI 讨论",
        "agents": ["codex", "claude"],
    },
    "architecture": {
        "name": "架构评审",
        "description": "双 AI 侧重架构安全 vs 工程实现的深度讨论",
        "agents": ["codex", "claude"],
    },
    "claude-only": {
        "name": "单 AI 深度分析",
        "description": "仅使用 Claude 进行独立深度分析",
        "agents": ["claude"],
    },
}


# ── Global Registry ─────────────────────────────────────────────

registry = AgentRegistry()
