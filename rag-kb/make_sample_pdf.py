"""生成样例论文 PDF（ReAct 论文节选，英文，纯标准库，无需额外依赖）。"""
import os


def esc(s: str) -> str:
    s = s.encode("ascii", "replace").decode("ascii")
    return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(path: str, title: str, paragraphs: list):
    lines = [title, ""]
    for p in paragraphs:
        words = p.split()
        cur = ""
        for w in words:
            if len(cur) + len(w) + 1 <= 95:
                cur = (cur + " " + w).strip()
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
        lines.append("")

    pages, cur_page = [], []
    for ln in lines:
        cur_page.append(ln)
        if len(cur_page) >= 46:
            pages.append(cur_page)
            cur_page = []
    if cur_page:
        pages.append(cur_page)

    page_objs = []
    contents = []
    for pg in pages:
        stream = "BT /F1 11 Tf 50 740 Td 14 TL\n" + "\n".join(
            f"({esc(ln)}) Tj T*" for ln in pg
        ) + "\nET"
        contents.append(stream)

    objs = []
    objs.append("<< /Type /Catalog /Pages 2 0 R >>")
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>")
    objs.append("<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for i, stream in enumerate(contents):
        page_id = 4 + 2 * i
        content_id = 5 + 2 * i
        objs.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        )
        objs.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")

    pdf = "%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(pdf.encode("latin-1")))
        pdf += f"{i} 0 obj\n{body}\nendobj\n"
    xref_pos = len(pdf.encode("latin-1"))
    n = len(objs) + 1
    pdf += f"xref\n0 {n}\n0000000000 65535 f \n"
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n"
    pdf += f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF"

    with open(path, "wb") as f:
        f.write(pdf.encode("latin-1"))
    print("PDF written:", path, os.path.getsize(path), "bytes")


PARAS = [
    "ReAct: Synergizing Reasoning and Acting in Language Models (excerpt).",
    "We propose ReAct, a simple yet effective method that synergizes reasoning and acting "
    "in large language models. ReAct prompts the model to generate interleaved chains of "
    "verbalized reasoning traces and task-specific actions.",
    "While existing work couples reasoning (Chain-of-Thought) and acting separately, ReAct "
    "combines them in a single loop: the model produces a Thought, then an Action, observes "
    "the result, and repeats until it reaches an answer.",
    "The key idea is that reasoning traces help the model induce, track, and update action "
    "plans, while actions let the model interface with external sources such as knowledge "
    "bases or environments to gather additional information.",
    "Concretely, at each step the model outputs: Thought (a natural language reasoning step), "
    "Action (an operation to call, e.g. Search[query]), and Observation (the result returned "
    "by the environment). This Thought-Action-Observation loop forms a trajectory.",
    "Experiments on question answering and embodied decision making show that ReAct "
    "outperforms reasoning-only or acting-only baselines, and produces more interpretable "
    "and trustworthy trajectories because the reasoning is explicit.",
    "A limitation is that ReAct relies on the environment returning useful observations; when "
    "the tool is noisy, the reasoning can drift. Future work includes learning policies that "
    "better decide when to reason versus act.",
]

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(__file__), "data", "raw", "papers", "react_paper.pdf")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    make_pdf(out, "ReAct: Synergizing Reasoning and Acting in Language Models", PARAS)
