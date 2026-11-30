"""Streamlit UI.   streamlit run app.py"""
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network

from graphrag.db import stats
from graphrag.retrieval import answer, subgraph

st.set_page_config(page_title="Movie Graph RAG", page_icon="🎬", layout="wide")
st.title("🎬 Movie Graph RAG")

COLORS = {"Movie": "#4C78A8", "Person": "#F58518", "Genre": "#54A24B",
          "Theme": "#B279A2", "Character": "#E45756"}

with st.sidebar:
    st.header("Settings")
    mode = st.radio("Retrieval mode", ["auto", "hybrid", "cypher"],
                    help="auto = LLM picks. hybrid = vector + graph. cypher = text-to-Cypher.")
    st.header("Graph stats")
    try:
        st.json(stats())
    except Exception as e:
        st.error(f"Neo4j not reachable: {e}")
    st.header("Try asking")
    examples = [
        "A movie about a heist that goes wrong",
        "Which actors appeared in the most movies?",
        "Who directed the most sci-fi films?",
        "Find movies about revenge and show who is connected to them",
    ]
    for ex in examples:
        if st.button(ex, use_container_width=True):
            st.session_state["pending"] = ex


def draw(rows):
    net = Network(height="480px", width="100%", bgcolor="#ffffff", font_color="#222",
                  cdn_resources="remote")
    for r in rows:
        net.add_node(r["mid"], label=r["mtitle"], color=COLORS["Movie"], shape="dot", size=22)
        nid = f"{r['nlabel']}:{r['nname']}"
        net.add_node(nid, label=r["nname"], color=COLORS.get(r["nlabel"], "#999"), size=12,
                     title=r["nlabel"])
        net.add_edge(r["mid"], nid, label=r["rel"].lower(), font={"size": 8})
    net.toggle_physics(True)
    components.html(net.generate_html(), height=500, scrolling=False)


if "history" not in st.session_state:
    st.session_state.history = []

for turn in st.session_state.history:
    with st.chat_message(turn["role"]):
        st.markdown(turn["content"])

q = st.chat_input("Ask about movies, people, genres, themes...") or st.session_state.pop("pending", None)
if q:
    st.session_state.history.append({"role": "user", "content": q})
    with st.chat_message("user"):
        st.markdown(q)
    with st.chat_message("assistant"):
        with st.spinner("Searching the graph..."):
            r = answer(q, mode)
        st.caption(f"Mode used: **{r['mode']}**")
        st.markdown(r["answer"])
        if r["cypher"]:
            with st.expander("Generated Cypher"):
                st.code(r["cypher"], language="cypher")
        if r["context"]:
            with st.expander("Retrieved context"):
                st.text(r["context"])
        edges = subgraph(r["movie_ids"])
        if edges:
            st.subheader("Retrieved subgraph")
            draw(edges)
    st.session_state.history.append({"role": "assistant", "content": r["answer"]})
