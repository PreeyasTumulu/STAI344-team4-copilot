import streamlit as st
import sys
import os
import yaml

# Ensure imports work from the root directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from core.llm_client import OllamaClient
from core.graph import CopilotGraph
from core.config import get_settings

st.set_page_config(page_title="AI Copilot - Team 4", layout="centered")
st.title("🤖 AI Copilot (Team 4)")

# Initialize session state for persistent client & rate limiting across re-renders
if "graph" not in st.session_state:
    st.session_state["graph"] = CopilotGraph()
if "linear_client" not in st.session_state:
    st.session_state["linear_client"] = OllamaClient()

# Sidebar live health status
with st.sidebar:
    st.subheader("System Status")
    try:
        health = st.session_state["linear_client"].check_health()
        if health["status"] == "ONLINE":
            st.success(f"🟢 Ollama Online ({health.get('latency_ms', 0):.1f}ms)")
            st.caption(f"Model: `{health.get('model')}`")
        elif health["status"] == "DEGRADED":
            st.warning(f"🟡 Model `{health.get('model')}` not found")
        else:
            st.error("🔴 Ollama Offline (`ollama serve`)")
    except Exception as e:
        st.error(f"🔴 Health Check Failed: {str(e)}")

# Mode selector
mode = st.radio("Execution Mode:", ["LangGraph Agent (Cyclic + Tools)", "Baseline Direct (Linear)"], horizontal=True)

# Load baseline externalized prompt for fallback mode
settings = get_settings()
system_prompt_path = settings.prompt_system_path
if not os.path.isabs(system_prompt_path):
    system_prompt_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', system_prompt_path))

with open(system_prompt_path, "r") as file:
    config = yaml.safe_load(file) or {}
    baseline_system_prompt = config.get("system_prompt", "")

user_input = st.text_input("Ask the copilot:")

if st.button("Send", type="primary"):
    if user_input:
        with st.spinner("Processing..."):
            try:
                if mode == "LangGraph Agent (Cyclic + Tools)":
                    graph = st.session_state["graph"]
                    state = graph.run(user_input)

                    if state.get("error"):
                        st.error(f"Error: {state['error']}")
                    else:
                        st.success(state["final_response"])
                        
                        # Intermediate thoughts & tool execution telemetry
                        if state.get("tool_calls"):
                            with st.expander("🔍 Intermediate Execution Trace & Tools", expanded=False):
                                for idx, call in enumerate(state["tool_calls"]):
                                    st.markdown(f"**Step {idx+1}: Tool Call** `{call['tool_name']}`")
                                    st.code(str(call.get("args")), language="json")
                                    if idx < len(state["tool_results"]):
                                        obs = state["tool_results"][idx]["observation"]
                                        st.markdown(f"**Observation:** `{obs}`")

                        m = state["metrics"]
                        st.caption(f"⏱️ Traversal Latency: {m['latency_ms']:.2f}ms | 🔄 Steps: {m['steps_taken']} | 🪙 Tokens: {m['prompt_tokens']} in / {m['completion_tokens']} out")

                else:
                    client = st.session_state["linear_client"]
                    result = client.generate(user_input, baseline_system_prompt)
                    if not result.get("ok", True) or result.get("error"):
                        st.error(result.get("error", "An error occurred during inference."))
                    else:
                        st.success(result["text"])
                        m = result.get("metrics", {})
                        st.caption(f"⏱️ Latency: {m.get('latency_ms', 0):.2f}ms | ⚡ TTFT: {m.get('ttft_ms', 0):.2f}ms | 🪙 Tokens: {m.get('prompt_tokens', 0)} in / {m.get('completion_tokens', 0)} out")
            except Exception as e:
                st.error(str(e))
