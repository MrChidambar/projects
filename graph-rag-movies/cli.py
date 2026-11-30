"""Terminal chat.  python cli.py [--mode auto|hybrid|cypher] ["question"]"""
import argparse

from graphrag.retrieval import answer


def show(q, mode):
    r = answer(q, mode)
    print(f"\n[{r['mode']}] {r['answer']}\n")
    if r["cypher"]:
        print(f"--- Cypher ---\n{r['cypher']}\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--mode", choices=["auto", "hybrid", "cypher"], default="auto")
    a = ap.parse_args()
    if a.question:
        show(a.question, a.mode)
    else:
        while (q := input("Question (blank to quit): ").strip()):
            show(q, a.mode)
