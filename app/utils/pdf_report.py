"""The results as a pdf, for the download button on the results page. Same sections and order as the
page. Charts are drawn with plain pdf shapes, so it only needs fpdf2. Uses the built in Helvetica
font, which can't do symbols like ★ or ✓, so latin() swaps those for plain text."""
from datetime import date

from fpdf import FPDF, FontFace, XPos, YPos

from utils import results

SWAP = {"—": "-", "–": "-", "’": "'", "‘": "'", "“": '"', "”": '"', "★": "*", "½": " 1/2", "✓": "Yes", "…": "...", "·": "-"}
BODY, SMALL = 11, 9


def latin(text):
    text = str(text)
    for a, b in SWAP.items():
        text = text.replace(a, b)
    return text.encode("latin-1", "replace").decode("latin-1")


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


class Report(FPDF):
    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", size=8)
        self.set_text_color(110)
        self.cell(0, 5, latin(f"PlanWise is an educational comparison tool and does not enroll you in a plan.   Page {self.page_no()}"), align="C")
        self.set_text_color(0)

    def heading(self, text, size=15):
        if self.get_y() > self.h - 50:
            self.add_page()
        self.ln(4)
        self.set_font("Helvetica", "B", size)
        self.multi_cell(0, 8, latin(text), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_font("Helvetica", size=BODY)
        self.ln(1)

    def text(self, body, size=BODY):
        self.set_font("Helvetica", size=size)
        for line in str(body).splitlines():
            line = line.strip()
            if not line:
                self.ln(2)
            elif line.startswith("- "):
                # indent the whole bullet, wrapped lines too
                self.cell(6, 6, "-", align="R")
                self.set_left_margin(self.l_margin + 8)
                self.set_x(self.l_margin)
                self.multi_cell(0, 6, latin(line[2:]), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
                self.set_left_margin(self.l_margin - 8)
            else:
                self.multi_cell(0, 6, latin(line), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def key_values(self, pairs):
        for label, value in pairs:
            self.set_font("Helvetica", "B", BODY)
            self.cell(45, 6, latin(label))
            self.set_font("Helvetica", size=BODY)
            self.multi_cell(0, 6, latin(value), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def legend(self, items):
        self.set_font("Helvetica", size=SMALL)
        for label, color in items:
            self.set_fill_color(*rgb(color))
            self.rect(self.get_x(), self.get_y() + 1.2, 3.5, 3.5, style="F")
            self.set_x(self.get_x() + 5)
            self.cell(self.get_string_width(latin(label)) + 8, 6, latin(label))
        self.ln(8)

    def bar_chart(self, rows, title):
        """Horizontal bars, one per plan, in rank order."""
        self.set_font("Helvetica", size=SMALL)
        self.cell(0, 5, latin(title))
        self.ln(6)
        seen = []
        for r in rows:
            if (r["group"], r["color"]) not in seen:
                seen.append((r["group"], r["color"]))
        self.legend(seen)
        label_w, value_w = 72, 24
        bar_w = self.w - self.l_margin - self.r_margin - label_w - value_w
        top = max(r["value"] for r in rows) or 1
        if self.get_y() + 7 * len(rows) > self.h - 25:
            self.add_page()
        for r in rows:
            y = self.get_y()
            self.set_font("Helvetica", "B" if r["best"] else "", SMALL)
            self.cell(label_w, 6, latin(f"{r['rank']}. {r['plan']}"[:46]))
            width = max(bar_w * r["value"] / top, 0.8)
            self.set_fill_color(*rgb(r["color"]))
            self.rect(self.l_margin + label_w, y + 1, width, 4, style="F")
            self.set_xy(self.l_margin + label_w + width + 2, y)
            self.cell(value_w, 6, latin(r["label"]))
            self.ln(7)

    def month_chart(self, rows):
        """12 vertical bars with the amount over each one."""
        seen = []
        for r in rows:
            if (r["phase"], r["color"]) not in seen:
                seen.append((r["phase"], r["color"]))
        self.legend(seen)
        height = 45
        if self.get_y() + height + 20 > self.h - 20:
            self.add_page()
        left, top_y = self.l_margin, self.get_y() + 5
        step = (self.w - self.l_margin - self.r_margin) / 12
        top = max(r["cost"] for r in rows) or 1
        for i, r in enumerate(rows):
            h = max(height * r["cost"] / top, 0.5)
            x = left + i * step + step * 0.2
            self.set_fill_color(*rgb(r["color"]))
            self.rect(x, top_y + height - h, step * 0.6, h, style="F")
            self.set_font("Helvetica", size=7)
            self.set_xy(left + i * step, top_y + height - h - 5)
            self.cell(step, 5, latin(r["label"].replace(".00", "")), align="C")
            self.set_font("Helvetica", size=SMALL)
            self.set_xy(left + i * step, top_y + height + 1)
            self.cell(step, 5, r["month"], align="C")
        self.set_y(top_y + height + 9)

    def table(self, rows, widths=None, size=SMALL):
        self.set_font("Helvetica", size=size)
        self.set_fill_color(255, 255, 255)
        self.set_draw_color(190)
        header = FontFace(emphasis="BOLD", fill_color=(235, 235, 235))
        with super().table(col_widths=widths, text_align="LEFT", line_height=5, first_row_as_headings=True,
                           headings_style=header, padding=1) as table:
            for row in rows:
                cells = table.row()
                for value in row:
                    cells.cell(latin(value))
        self.ln(3)


def make_pdf(ranking, sections, answers, names, not_included, reworded, current=None, unlisted=()):
    """sections is report.sections() of the plain-language report. answers is [(label, value)] of what
    the person told us. Returns the pdf as bytes."""
    pdf = Report(format="letter")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 10, "Your PlanWise report")
    pdf.ln(10)
    pdf.set_font("Helvetica", size=SMALL)
    pdf.set_text_color(90)
    pdf.multi_cell(0, 5, latin(f"Made on {date.today():%B} {date.today().day}, {date.today().year}. Estimates from Medicare's 2026 plan data for Michigan, not price quotes."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0)

    pdf.heading("What you told us", 13)
    pdf.key_values(answers)

    plans = results.top_plans(ranking)
    best = plans[0]
    pdf.heading(("Your best match: " if best["group"] == 1 or not ranking["has_drugs"] else "Closest match: ") + best["plan_name"])
    pdf.text("\n".join(("Yes:  " if ok else "Check:  ") + text for ok, text in results.checks(best, ranking, names)))
    if results.versus_current(ranking, current):
        pdf.text(results.versus_current(ranking, current))
    pdf.text(sections.get("Your best match", ""))
    for note in results.notes(ranking, names, not_included, unlisted):
        pdf.text("Note: " + note, SMALL)

    rows, title = results.compare_rows(ranking, current)
    pdf.heading(f"How the {len(rows)} plans compare")
    pdf.bar_chart(rows, title)
    if results.tie_note(ranking):
        pdf.text(results.tie_note(ranking), SMALL)
    pdf.text(sections.get("Other plans to consider", ""))

    pdf.heading("Top plans side by side")
    table = results.side_by_side(plans, ranking, names)
    pdf.table([[label] + values for label, values in table], widths=(34,) + (48,) * len(plans))

    months = results.month_rows(best) if ranking["has_drugs"] and not ranking["extra_help"] else []
    if months:
        pdf.heading("Your year, month by month: " + best["plan_name"])
        pdf.month_chart(months)
        pdf.text(results.month_note(best), SMALL)

    pdf.heading("Before you enroll")
    pdf.text(sections.get("Questions to ask before you enroll", ""))
    pdf.text("\n".join("- " + line for line in results.ENROLL))
    pdf.text(results.DATA_YEAR_NOTE, SMALL)

    pdf.heading("All plans", 13)
    money = "Premium with Extra Help" if ranking["extra_help"] else "Yearly total" if ranking["has_drugs"] else "Premium"
    pdf.table([["#", "Plan", "Coverage", money, "Stars"]] + [
        [str(r["rank"]), r["plan"], r["group"], r["label"], r["stars"]] for r in rows], widths=(8, 70, 50, 30, 16))

    pdf.heading("How we ranked the plans", 13)
    pdf.text("\n".join("- " + line for line in ranking["method"]), SMALL)
    pdf.heading("About these estimates", 13)
    about = results.ABOUT + (["The plain-language parts were reworded by an AI model from our estimates. "
                              "The plans, their order and all the numbers come from our estimates."] if reworded else [])
    pdf.text("\n".join("- " + line for line in about), SMALL)
    pdf.heading("What the words mean", 13)
    pdf.text("\n".join(f"- {term}: {meaning}" for term, meaning in results.GLOSSARY.items()), SMALL)
    return bytes(pdf.output())
