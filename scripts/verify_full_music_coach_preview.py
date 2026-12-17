"""Exercise normal navigation in the complete app over its live Streamlit session."""
import asyncio
import json
from pathlib import Path

from google.protobuf.json_format import MessageToDict
from streamlit.proto.BackMsg_pb2 import BackMsg
from streamlit.proto.ForwardMsg_pb2 import ForwardMsg
from websockets.asyncio.client import connect


async def main():
    async with connect("ws://127.0.0.1:8771/_stcore/stream", subprotocols=["streamlit"],
                       origin="http://127.0.0.1:8771", max_size=32*1024*1024) as ws:
        page_hash = ""
        controls = {}
        values = {}
        async def run(key=None, value=None):
            nonlocal page_hash
            request = BackMsg()
            request.rerun_script.query_string = ""
            request.rerun_script.page_script_hash = page_hash
            for identifier, (kind, data) in controls.items():
                if kind == "button": continue
                stored = values.get(identifier)
                if not stored: continue
                field, current = stored
                widget = request.rerun_script.widget_states.widgets.add()
                widget.id = identifier
                if field.endswith("_array_value"):
                    getattr(widget, field).data.extend(current)
                else: setattr(widget, field, current)
            if key:
                matches = [(kind, data) for identifier, (kind, data) in controls.items() if identifier.endswith("-" + key)]
                if not matches:
                    raise AssertionError("Control missing: " + key + " ; available: " + str([(kind, d.get('label'), identifier.rsplit('-',1)[-1]) for identifier,(kind,d) in controls.items()]))
                kind, data = matches[0]
                widget = next((w for w in request.rerun_script.widget_states.widgets if w.id == data["id"]), None)
                if widget is None:
                    widget = request.rerun_script.widget_states.widgets.add()
                    widget.id = data["id"]
                if kind == "button": widget.trigger_value = True
                elif kind == "selectbox": widget.string_value = value
                elif kind == "radio": widget.string_value = value
                elif kind == "button_group":
                    option = next(o for o in data["options"] if value in o["content"])
                    widget.ClearField("string_array_value")
                    widget.string_array_value.data.append((option.get("content_icon", "") + " " + option["content"]).strip())
                else: raise AssertionError("Unhandled widget: " + kind)
                if kind != "button":
                    field = widget.WhichOneof("value")
                    values[data["id"]] = (field, list(getattr(widget, field).data) if field.endswith("_array_value") else getattr(widget, field))
            await ws.send(request.SerializeToString())
            messages = []
            fresh = {}
            for _ in range(8000):
                raw = await asyncio.wait_for(ws.recv(), timeout=180)
                if not isinstance(raw, bytes): continue
                m = ForwardMsg(); m.ParseFromString(raw)
                if m.WhichOneof("type") == "new_session": page_hash = m.new_session.page_script_hash
                if m.WhichOneof("type") == "delta" and m.delta.HasField("new_element"):
                    element = MessageToDict(m.delta.new_element, preserving_proto_field_name=True)
                    if "exception" in element: raise AssertionError(element["exception"].get("message"))
                    for kind, data in element.items():
                        if isinstance(data, dict) and "id" in data:
                            fresh[data["id"]] = (kind, data)
                    messages.append(element)
                elif m.WhichOneof("type") == "delta" and m.delta.HasField("add_block"):
                    messages.append({"block": MessageToDict(m.delta.add_block, preserving_proto_field_name=True)})
                if m.WhichOneof("type") == "script_finished" and m.script_finished == 0:
                    controls.clear(); controls.update(fresh)
                    for identifier, (kind, data) in fresh.items():
                        if kind in {"selectbox", "radio"}:
                            default = data.get("raw_value", data.get("options", [""])[data.get("default", 0)])
                            if data.get("set_value") or identifier not in values:
                                values[identifier] = ("string_value", default)
                        elif kind == "button_group":
                            if "raw_values" in data:
                                values[identifier] = ("string_array_value", data["raw_values"])
                        elif kind == "checkbox":
                            values.setdefault(identifier, ("bool_value", data.get("default", False)))
                        elif kind == "slider":
                            values.setdefault(identifier, ("double_array_value", data.get("default", [])))
                    return json.dumps(messages, ensure_ascii=False)
            raise AssertionError("Full app did not finish")
        await run()
        print("Booted real application", flush=True)
        await run("studio_quick_nav_btn_picker")
        print("Opened Songs", flush=True)
        dropdown = next(data for _, data in controls.values() if data.get("id", "").endswith("-matching_song_dropdown"))
        selected = next(option for option in dropdown["options"] if option.startswith("Autumn Leaves"))
        await run("matching_song_dropdown", selected)
        print("Selected " + selected, flush=True)
        await run("studio_quick_nav_btn_creative")
        await run("creative_lab_analysis_mode", "Improvisation Intelligence")
        coaching = await run("improv_intelligence_tab", "Song-Aware Coaching")
        assert "Coaching approach" in coaching, "Existing tab did not render the integrated approach selector"
        print("Opened existing Song-Aware Coaching tab", flush=True)
        development = await run("song_coach_lesson_mode", "Develop an idea through the song")
        assert "Development level" in development and "Turn the idea into music" in development
        print("Opened integrated idea development mode", flush=True)
        for groove in ("Bossa nova", "Jazz swing", "Funk groove", "Samba"):
            changed = await run("song_coach_shared_groove", groove)
            Path(__file__).resolve().parents[1].joinpath(".preview_data/song_coach_full/groove-live-diagnostics.json").write_text(changed, encoding="utf-8")
            assert "Groove: " + groove in changed, "Groove reverted: " + groove
            print("Verified shared groove " + groove, flush=True)
        build_id = next(data["id"] for _, data in controls.values() if data.get("label") == "Turn the idea into music")
        build_key = build_id.split("-", 2)[-1]
        built = await run(build_key)
        if "Show complete sheet music" not in built:
            print("Build diagnostics:", json.dumps([e for e in json.loads(built) if any(k in e for k in ("alert", "heading", "radio"))], ensure_ascii=True)[:6000], flush=True)
        assert "Show complete sheet music" in built and "Practice Tips" in built
        assert "cloud_configured" in built and "false" in built
        result = {"url": "http://127.0.0.1:8771", "entrypoint": "streamlit_music_practice_app.py via isolation bootstrap",
                  "route": ["Songs", "Autumn Leaves", "Creative Lab", "Improvisation Intelligence", "Song-Aware Coaching", "Develop an idea through the song"],
                  "generation": "normal integrated build produced teaching controls and notation",
                  "cloud_configured": False, "production_persistence_replaced": False}
        destination = Path(__file__).parent / "evidence-song-coach-development" / "full-app-live-verification.json"
        destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2), flush=True)


if __name__ == "__main__":
    asyncio.run(main())
