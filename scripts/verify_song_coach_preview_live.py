"""Verify the actual local Streamlit session, not just its HTTP health endpoint.

Uses Streamlit's existing protobuf/WebSocket protocol; does not launch a browser.
"""
import asyncio
import json
from pathlib import Path

from google.protobuf.json_format import MessageToDict
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.asyncio.client import connect


async def verify(port=8769):
    output = {"url": f"http://127.0.0.1:{port}", "verification": "live Streamlit protocol; not browser screenshot verification"}
    page_hash = ""
    buttons = {}
    async with connect(f"ws://127.0.0.1:{port}/_stcore/stream", subprotocols=["streamlit"],
                       origin=f"http://127.0.0.1:{port}", max_size=32 * 1024 * 1024) as ws:
        async def run(button=None):
            nonlocal page_hash
            request = BackMsg()
            request.rerun_script.query_string = "preview_verification=live"
            request.rerun_script.page_script_hash = page_hash
            if button:
                widget = request.rerun_script.widget_states.widgets.add()
                widget.id = buttons[button]
                widget.trigger_value = True
            await ws.send(request.SerializeToString())
            messages = []
            for _ in range(3000):
                raw = await asyncio.wait_for(ws.recv(), timeout=90)
                if not isinstance(raw, bytes):
                    continue
                message = ForwardMsg()
                message.ParseFromString(raw)
                kind = message.WhichOneof("type")
                data = MessageToDict(message, preserving_proto_field_name=True)
                messages.append(data)
                if kind == "new_session":
                    page_hash = message.new_session.page_script_hash
                if kind == "delta" and message.delta.HasField("new_element"):
                    element = message.delta.new_element
                    if element.HasField("button"):
                        buttons[element.button.label] = element.button.id
                    if element.HasField("exception"):
                        raise AssertionError(element.exception.message)
                if kind == "script_finished" and message.script_finished == 0:
                    return json.dumps(messages, ensure_ascii=False)
            raise AssertionError("No successful script_finished message")

        initial = await run()
        assert "Song-Aware Coaching - isolated musical review" in initial
        assert "feature/song-aware-idea-development-20261215" in initial
        assert "idea-development-4" in initial
        assert "d43d672a9f82" in initial
        identity = None
        for message in json.loads(initial):
            body = message.get("delta", {}).get("new_element", {}).get("json", {}).get("body")
            if body:
                candidate = json.loads(body)
                if isinstance(candidate, dict) and "source_fingerprint" in candidate:
                    identity = candidate
        assert identity is not None, "No rendered preview identity"
        root = Path(__file__).resolve().parents[1]
        assert Path(identity["worktree"]).resolve() == root
        assert Path(identity["module_paths"]["coaching_ui"]).resolve() == root / "song_coach_development_ui.py"
        import hashlib
        digest = hashlib.sha256()
        for file in sorted(root.glob("song_coach*.py")) + [root / "scripts" / "preview_song_coach.py"]:
            digest.update(file.name.encode())
            digest.update(file.read_bytes())
        assert identity["source_fingerprint"] == digest.hexdigest()[:16]
        import psutil
        listeners = {c.pid for c in psutil.net_connections(kind="tcp")
                     if c.status == "LISTEN" and c.laddr.port == port}
        assert listeners == {identity["process_id"]}, "Ambiguous preview listener"
        assert Path(psutil.Process(identity["process_id"]).cwd()).resolve() == root
        output["application_identity"] = identity
        output["exclusive_listener"] = identity["process_id"]
        output["initial_render"] = "correct title, branch, baseline and engine version"
        assert "Use this starting idea" in buttons
        imported = await run("Use this starting idea")
        assert "Hear unchanged original" in imported
        output["source_import"] = "original retained and audition control rendered"
        built = await run("Turn the idea into music")
        assert "Practice support" in built and "Learn the development process" in built
        assert "Prepare demonstration" in buttons
        output["generation"] = "notation, teaching steps, reduced-support and demonstration controls rendered"
        playback = await run("Prepare demonstration")
        assert "songCoachLoop" in playback
        output["playback_preparation"] = "audio and shared loop transport delivered in live iframe"
    return output


if __name__ == "__main__":
    result = asyncio.run(verify())
    destination = Path(__file__).parent / "evidence-song-coach-development" / "preview-live-verification.json"
    destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
