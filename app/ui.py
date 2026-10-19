import streamlit as st
import sys
import os
import yaml

# Ensure imports work from the root directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from core.wrapper import CappedOllamaClient
from core.graph import CopilotGraph

st.set_page_config(page_title="AI Copilot - Team 4", layout="centered")
st.title("🤖 AI Copilot (Team 4444)")

# Mode selector
mode = st.radio("Execution Mode:", ["LangGraph Agent (Cyclic + Tools)", "Baseline Direct (Linear)"], horizontal=True)

# Load baseline externalized prompt for fallback mode
with open("prompts/v1_system.yaml", "r") as file:
    config = yaml.safe_load(file)
    baseline_system_prompt = config.get("system_prompt", "")

user_input = st.text_input("Ask the copilot:")

if st.button("Send", type="primary"):
    if user_input:
        with st.spinner("Processing..."):
            try:
                if mode == "LangGraph Agent (Cyclic + Tools)":
                    graph = CopilotGraph()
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
                    client = CappedOllamaClient(model_name="llama3")
                    result = client.generate(user_input, baseline_system_prompt)
                    if "error" in result:
                        st.error(result["error"])
                    else:
                        st.success(result["text"])
                        st.caption(f"⏱️ Latency: {result['metrics']['latency_ms']:.2f}ms | 🪙 Tokens: {result['metrics']['simulated_prompt_tokens']} in / {result['metrics']['simulated_completion_tokens']} out")
            except Exception as e:
                st.error(str(e))
