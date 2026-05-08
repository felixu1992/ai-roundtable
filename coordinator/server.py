"""asyncio HTTP Server — REST API + SSE 实时事件流"""

import argparse
import asyncio
import json
import os
import re
import uuid
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from . import orchestrator
from .agents import registry, PRESETS


# ── Session State ───────────────────────────────────────────────

class DiscussionSession:
    """一个讨论会话的状态"""

    def __init__(self, session_id, question, agent_names=None, cwd=None, max_rounds=6):
        self.id = session_id
        self.question = question
        self.agent_names = agent_names or ["codex", "claude"]
        self.cwd = cwd
        self.max_rounds = max_rounds
        self.status = "pending"  # pending | running | waiting_input | completed | error
        self.current_round = 0
        self.history = []
        self.summary = None
        self.human_qa = []
        self.human_context = ""
        self.error = None

        # SSE subscribers
        self._event_queues = []
        # Event buffer: stores all events for replay when SSE connects late
        self._event_buffer = []
        # Input waiter
        self._input_event = None
        self._input_questions = []
        self._input_answers = None

    def subscribe(self):
        """创建一个 SSE 事件队列，并回放缓冲的事件"""
        queue = asyncio.Queue()
        # Replay buffered events so late subscribers don't miss anything
        for payload in self._event_buffer:
            queue.put_nowait(payload)
        self._event_queues.append(queue)
        return queue

    def unsubscribe(self, queue):
        if queue in self._event_queues:
            self._event_queues.remove(queue)

    async def emit(self, event_type, data):
        """向所有 SSE 订阅者推送事件，并缓冲以备回放"""
        payload = json.dumps({"type": event_type, "data": data}, ensure_ascii=False)
        self._event_buffer.append(payload)
        for q in self._event_queues:
            await q.put(payload)

    async def wait_for_input(self, questions):
        """暂停讨论，等待前端提交用户输入"""
        self.status = "waiting_input"
        self._input_questions = questions
        self._input_event = asyncio.Event()
        self._input_answers = None

        await self.emit("input_required", {
            "questions": questions,
        })

        await self._input_event.wait()
        self.status = "running"
        return self._input_answers or [""] * len(questions)

    def submit_input(self, answers):
        """前端提交用户回答"""
        self._input_answers = answers
        self._input_event.set()


# ── Session Manager ─────────────────────────────────────────────

_sessions = {}


def create_session(question, agent_names=None, cwd=None, max_rounds=6):
    session_id = uuid.uuid4().hex[:12]
    session = DiscussionSession(
        session_id, question,
        agent_names=agent_names, cwd=cwd, max_rounds=max_rounds,
    )
    _sessions[session_id] = session
    return session


def get_session(session_id):
    return _sessions.get(session_id)


# ── Run Discussion Task ─────────────────────────────────────────

async def _run_discussion(session):
    """在后台运行完整讨论流程"""
    try:
        session.status = "running"

        def on_chunk(agent_name, round_num, chunk):
            asyncio.ensure_future(session.emit("agent_output", {
                "agent": agent_name,
                "round": round_num,
                "chunk": chunk,
            }))

        def on_round_complete(round_num, results):
            session.current_round = round_num
            asyncio.ensure_future(session.emit("round_complete", {
                "round": round_num,
                "results": results,
            }))

        async def wait_for_input(questions):
            return await session.wait_for_input(questions)

        result = await orchestrator.run_full_discussion(
            question=session.question,
            agent_names=session.agent_names,
            cwd=session.cwd,
            max_rounds=session.max_rounds,
            on_chunk=on_chunk,
            on_round_complete=on_round_complete,
            wait_for_input=wait_for_input,
        )

        session.history = result["history"]
        session.summary = result["summary"]
        session.human_qa = result["human_qa"]
        session.human_context = result["human_context"]
        session.status = "completed"

        await session.emit("discussion_done", {
            "summary": session.summary,
        })

    except Exception as e:
        session.status = "error"
        session.error = str(e)
        await session.emit("error", {"message": str(e)})


# ── HTTP Request Handler ────────────────────────────────────────

class HTTPHandler:
    """基于 asyncio 的 HTTP 请求处理器"""

    def __init__(self, port=8765):
        self.port = port

    async def handle_request(self, reader, writer):
        """处理一个 HTTP 请求"""
        try:
            request_line = await asyncio.wait_for(reader.readline(), timeout=30)
            if not request_line:
                writer.close()
                return

            request_line = request_line.decode().strip()
            parts = request_line.split(" ")
            if len(parts) < 2:
                writer.close()
                return

            method, raw_path = parts[0], parts[1]

            # Read headers
            headers = {}
            content_length = 0
            while True:
                line = await asyncio.wait_for(reader.readline(), timeout=30)
                line = line.decode().strip()
                if not line:
                    break
                if ":" in line:
                    key, val = line.split(":", 1)
                    headers[key.strip().lower()] = val.strip()
                    if key.strip().lower() == "content-length":
                        content_length = int(val.strip())

            # Read body
            body = b""
            if content_length > 0:
                body = await asyncio.wait_for(reader.readexactly(content_length), timeout=30)

            # Route
            parsed = urlparse(raw_path)
            path = parsed.path
            status, response_headers, response_body = await self._route(
                method, path, body, headers
            )

            # Send response
            status_text = status.phrase if isinstance(status, HTTPStatus) else "OK"
            status_code = status.value if isinstance(status, HTTPStatus) else status
            resp_line = "HTTP/1.1 %d %s\r\n" % (status_code, status_text)
            writer.write(resp_line.encode())

            for k, v in response_headers.items():
                writer.write(("%s: %s\r\n" % (k, v)).encode())
            writer.write(b"\r\n")

            if isinstance(response_body, bytes):
                writer.write(response_body)
            elif hasattr(response_body, "__aiter__"):
                try:
                    async for chunk in response_body:
                        writer.write(chunk)
                        await writer.drain()
                except (ConnectionResetError, BrokenPipeError):
                    pass
            writer.write(b"")
            await writer.drain()

        except asyncio.TimeoutError:
            pass
        except Exception:
            pass
        finally:
            try:
                writer.close()
            except Exception:
                pass

    async def _route(self, method, path, body, headers):
        """路由请求到对应处理器"""
        # CORS preflight
        if method == "OPTIONS":
            return HTTPStatus.OK, self._cors_headers(), b""

        # Health check
        if path == "/api/health" and method == "GET":
            return self._json_response({"status": "ok"})

        # List available agents
        if path == "/api/agents" and method == "GET":
            return self._json_response({"agents": registry.all_info()})

        # List presets
        if path == "/api/presets" and method == "GET":
            result = []
            for key, preset in PRESETS.items():
                result.append({
                    "id": key,
                    "name": preset["name"],
                    "description": preset["description"],
                    "agents": preset["agents"],
                })
            return self._json_response({"presets": result})

        # Create discussion
        if path == "/api/discussion" and method == "POST":
            return await self._handle_create_discussion(body)

        # SSE events
        match = re.match(r"^/api/discussion/([a-f0-9]+)/events$", path)
        if match and method == "GET":
            session_id = match.group(1)
            return await self._handle_events(session_id)

        # Submit input
        match = re.match(r"^/api/discussion/([a-f0-9]+)/input$", path)
        if match and method == "POST":
            session_id = match.group(1)
            return await self._handle_submit_input(session_id, body)

        # Get discussion
        match = re.match(r"^/api/discussion/([a-f0-9]+)$", path)
        if match and method == "GET":
            session_id = match.group(1)
            return self._handle_get_discussion(session_id)

        # Get brief
        match = re.match(r"^/api/discussion/([a-f0-9]+)/brief$", path)
        if match and method == "GET":
            session_id = match.group(1)
            return self._handle_get_brief(session_id)

        return self._json_response({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

    async def _handle_create_discussion(self, body):
        data = json.loads(body) if body else {}
        question = data.get("question", "")
        if not question:
            return self._json_response(
                {"error": "question is required"}, status=HTTPStatus.BAD_REQUEST,
            )

        cwd = data.get("repo") or data.get("cwd")
        if cwd and not os.path.isdir(cwd):
            return self._json_response(
                {"error": "repo path does not exist"}, status=HTTPStatus.BAD_REQUEST,
            )

        # Resolve agent list: explicit agents > preset > default
        agent_names = data.get("agents")
        preset_id = data.get("preset")

        if agent_names:
            # Validate agents
            for name in agent_names:
                if not registry.get(name):
                    return self._json_response(
                        {"error": "Unknown agent: %s" % name},
                        status=HTTPStatus.BAD_REQUEST,
                    )
        elif preset_id and preset_id in PRESETS:
            agent_names = PRESETS[preset_id]["agents"]
        else:
            agent_names = ["codex", "claude"]

        max_rounds = data.get("max_rounds", 6)
        session = create_session(
            question, agent_names=agent_names, cwd=cwd, max_rounds=max_rounds,
        )

        # Start discussion in background
        asyncio.ensure_future(_run_discussion(session))

        return self._json_response({
            "id": session.id,
            "status": session.status,
            "agents": session.agent_names,
        }, status=HTTPStatus.CREATED)

    async def _handle_events(self, session_id):
        session = get_session(session_id)
        if not session:
            return self._json_response({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

        queue = session.subscribe()

        async def event_stream():
            try:
                init_data = json.dumps({
                    "type": "connected",
                    "data": {"id": session.id, "status": session.status},
                }, ensure_ascii=False)
                yield ("event: message\ndata: %s\n\n" % init_data).encode()

                while True:
                    try:
                        payload = await asyncio.wait_for(queue.get(), timeout=30)
                        yield ("event: message\ndata: %s\n\n" % payload).encode()
                    except asyncio.TimeoutError:
                        yield b": keepalive\n\n"
                        continue

                    if session.status in ("completed", "error"):
                        while not queue.empty():
                            try:
                                payload = queue.get_nowait()
                                yield ("event: message\ndata: %s\n\n" % payload).encode()
                            except asyncio.QueueEmpty:
                                break
                        break
            finally:
                session.unsubscribe(queue)

        headers = self._cors_headers()
        headers["Content-Type"] = "text/event-stream"
        headers["Cache-Control"] = "no-cache"
        headers["Connection"] = "keep-alive"
        return HTTPStatus.OK, headers, event_stream()

    async def _handle_submit_input(self, session_id, body):
        session = get_session(session_id)
        if not session:
            return self._json_response({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

        if session.status != "waiting_input":
            return self._json_response(
                {"error": "Session is not waiting for input"},
                status=HTTPStatus.BAD_REQUEST,
            )

        data = json.loads(body) if body else {}
        answers = data.get("answers", [])
        session.submit_input(answers)
        return self._json_response({"status": "resumed"})

    def _handle_get_discussion(self, session_id):
        session = get_session(session_id)
        if not session:
            return self._json_response({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

        return self._json_response({
            "id": session.id,
            "status": session.status,
            "question": session.question,
            "agents": session.agent_names,
            "current_round": session.current_round,
            "total_rounds": len(session.history),
            "max_rounds": session.max_rounds,
            "history": session.history,
            "summary": session.summary,
            "human_qa": session.human_qa,
            "error": session.error,
        })

    def _handle_get_brief(self, session_id):
        session = get_session(session_id)
        if not session:
            return self._json_response({"error": "Not Found"}, status=HTTPStatus.NOT_FOUND)

        if not session.summary:
            return self._json_response(
                {"error": "Summary not available yet"},
                status=HTTPStatus.BAD_REQUEST,
            )

        return self._json_response({"summary": session.summary})

    # ── Helpers ──────────────────────────────────────────────────

    def _cors_headers(self):
        return {
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type",
        }

    def _json_response(self, data, status=HTTPStatus.OK):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        headers = self._cors_headers()
        headers["Content-Type"] = "application/json; charset=utf-8"
        headers["Content-Length"] = str(len(body))
        return status, headers, body


# ── Server Start ────────────────────────────────────────────────

async def start_server(host="127.0.0.1", port=8765):
    handler = HTTPHandler(port=port)
    server = await asyncio.start_server(
        handler.handle_request, host, port,
    )
    print("AI Roundtable Server started at http://%s:%d" % (host, port))
    print("API endpoints:")
    print("  GET    /api/agents               List available agents")
    print("  GET    /api/presets               List presets")
    print("  POST   /api/discussion            Create discussion")
    print("  GET    /api/discussion/:id         Get status")
    print("  GET    /api/discussion/:id/events  SSE stream")
    print("  POST   /api/discussion/:id/input   Submit answers")
    print("  GET    /api/discussion/:id/brief   Get decision brief")
    print("  GET    /api/health                 Health check")
    async with server:
        await server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description="AI Roundtable Server")
    parser.add_argument("--host", default="127.0.0.1", help="Host (default: 127.0.0.1)")
    parser.add_argument("--port", "-p", type=int, default=8765, help="Port (default: 8765)")
    args = parser.parse_args()

    asyncio.run(start_server(host=args.host, port=args.port))


if __name__ == "__main__":
    main()
