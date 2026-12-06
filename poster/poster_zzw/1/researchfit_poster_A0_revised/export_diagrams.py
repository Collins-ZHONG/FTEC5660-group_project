"""Extract the four Mermaid diagrams from the architecture report."""

from pathlib import Path
import re


ROOT = Path(__file__).resolve().parent
REPORT = ROOT.parents[1] / "report" / "researchfit_matching_and_architecture_en.md"
OUTPUT = ROOT / "diagrams"
NAMES = (
    "01_application_architecture",
    "02_end_to_end_workflow",
    "03_matching_computation",
    "04_evidence_to_email_sequence",
)


def main() -> None:
    source = REPORT.read_text(encoding="utf-8")
    diagrams = re.findall(r"```mermaid\s*\n(.*?)\n```", source, flags=re.DOTALL)
    if len(diagrams) != len(NAMES):
        raise ValueError(f"Expected {len(NAMES)} Mermaid diagrams, found {len(diagrams)}")
    OUTPUT.mkdir(exist_ok=True)
    for name, diagram in zip(NAMES, diagrams):
        path = OUTPUT / f"{name}.mmd"
        path.write_text(diagram.rstrip() + "\n", encoding="utf-8")
        print(path)


if __name__ == "__main__":
    main()
