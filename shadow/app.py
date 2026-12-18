"""Shadow mode dashboard. Run: streamlit run shadow/app.py

Reads shadow/shadow_log.jsonl (create it with python shadow/run_shadow.py).
Uses plotly only; altair is not needed.
"""
import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

HERE = Path(__file__).parent
st.set_page_config(page_title="TriageOps shadow mode", layout="wide")
st.title("TriageOps shadow mode: agent vs human routing")

log = HERE / "shadow_log.jsonl"
if not log.exists():
    st.error("No shadow log yet. Run: python shadow/run_shadow.py")
    st.stop()

df = pd.DataFrame([json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()])
summary = json.loads((HERE / "summary.json").read_text())
st.caption(summary["note"])

c1, c2, c3, c4 = st.columns(4)
c1.metric("Agent / human agreement", f"{summary['agreement_rate'] * 100:.1f}%")
c2.metric("Agreement when agent is confident", f"{summary['agreement_when_agent_confident'] * 100:.1f}%")
c3.metric("Human routing accuracy", f"{summary['human_accuracy'] * 100:.1f}%")
c4.metric("Agent routing accuracy", f"{summary['agent_accuracy'] * 100:.1f}%")

df["agree"] = df["human_group"] == df["agent_group"]
by_group = df.groupby("human_group")["agree"].mean().reset_index()
by_group["agree"] = (by_group["agree"] * 100).round(1)
fig = px.bar(by_group, x="human_group", y="agree", labels={"agree": "agreement %", "human_group": "human routed to"},
             title="Agreement by the group the human picked", range_y=[0, 100])
st.plotly_chart(fig, use_container_width=True)

st.subheader("Disagreements")
# st.table renders plain HTML, which reads better in screenshots than the canvas grid
st.table(df.loc[~df["agree"], ["id", "text", "human_group", "agent_group", "true_group", "agent_confidence"]]
         .set_index("id"))
