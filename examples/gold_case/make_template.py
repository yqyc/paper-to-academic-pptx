#!/usr/bin/env python3
"""Generate the gold_case template.pptx locally (the Skill package ships text files only).

The template is a default python-pptx presentation (Office theme, 16:9-free 4:3 default)
plus one sample slide that the Skill should remove when inheriting the template.
"""
import argparse

from pptx import Presentation


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="template.pptx")
    a = ap.parse_args()
    prs = Presentation()
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = "TEMPLATE SAMPLE - remove me"
    prs.save(a.out)
    print("template written:", a.out)


if __name__ == "__main__":
    main()
