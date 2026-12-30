"""The README's pipeline diagram is written by hand, so check it against the real graph."""
import re
from pathlib import Path

from graph.builder import build_graph

README = Path(__file__).parent.parent / "README.md"
EDGE = re.compile(r"^\s*(\w+)\s+(-->|-\.->)(?:\|[^|]*\|)?\s+(\w+)\s*$", re.M)


def test_readme_diagram_matches_the_graph():
    diagram = re.search(r"```mermaid\n(.*?)```", README.read_text(), re.S).group(1)
    drawn = {(source, target, arrow == "-.->") for source, arrow, target in EDGE.findall(diagram)}
    actual = {(e.source, e.target, e.conditional) for e in build_graph().get_graph().edges}
    assert drawn == actual
