"""The results as a pdf, for the download button on the results page. Same order as the page, but the
chart has the stars on it so there's no separate table of all the plans, and how we ranked, about the estimates and the glossary are in
an appendix on their own page. Charts are drawn with plain pdf shapes, so it only needs fpdf2. Uses the built in Helvetica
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
        """Horizontal bars, one per plan, in rank order, with the stars after each amount. Each group
        (covers all your drugs or not) gets a small heading too, so it still reads in black and white.
        It goes on onto the next page between bars, with the group heading again, so page one isn't left
        half empty. It only starts on a new page if fewer than 3 bars would fit."""
        self.set_font("Helvetica", size=SMALL)
        self.set_text_color(90)
        self.cell(0, 5, latin(title))
        self.set_text_color(0)
        self.ln(6)
        label_w, value_w = 72, 36
        bar_w = self.w - self.l_margin - self.r_margin - label_w - value_w
        top = max(r["value"] for r in rows) or 1
        bottom = self.h - self.b_margin - 7  # room left for one more bar
        if self.get_y() + 6 + 3 * 7 > bottom:
            self.add_page()

        def group_heading(r, more=""):
            self.set_font("Helvetica", "B", SMALL)
            self.set_text_color(*rgb(r["color"]))
            self.cell(0, 6, latin(r["group"] + more))
            self.set_text_color(0)
            self.ln(6)

        group = None
        for i, r in enumerate(rows):
            # if only the last bar would go onto the next page, move the last two together
            alone = i == len(rows) - 2 and self.get_y() + 7 > bottom
            if r["group"] != group:
                if self.get_y() + 6 + 7 > bottom or (alone or i == len(rows) - 2 and self.get_y() + 6 + 7 > bottom):
                    self.add_page()  # don't leave a heading alone at the bottom
                group = r["group"]
                group_heading(r)
            elif self.get_y() > bottom or alone:
                self.add_page()
                group_heading(r, " (continued)")
            y = self.get_y()
            self.set_font("Helvetica", "B" if r["best"] else "", SMALL)
            self.cell(label_w, 6, latin(f"{r['rank']}. {r['plan']}"[:46]))
            width = max(bar_w * r["value"] / top, 0.8)
            self.set_fill_color(*rgb(r["color"]))
            self.rect(self.l_margin + label_w, y + 1, width, 4, style="F")
            self.set_xy(self.l_margin + label_w + width + 2, y)
            stars = "no rating" if r["stars"] == "—" else f"{r['stars']} stars"
            self.cell(value_w, 6, latin(f"{r['label']}  ({stars})"))
            self.ln(7)
        self.ln(2)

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

    def check_marks(self, items):
        """The best match's checks on one line where they fit: a green check for what's fine, an orange !
        for what to check. Helvetica can't draw ✔ or ⚠, so the check comes from ZapfDingbats (built into
        every pdf reader) and the ! is drawn as a circle."""
        right = self.w - self.r_margin
        self.set_x(self.l_margin)
        for ok, text in items:
            self.set_font("Helvetica", size=BODY)
            width = 5 + self.get_string_width(latin(text))
            if self.get_x() > self.l_margin and self.get_x() + width > right:
                self.ln(6)
            if self.get_x() + width > right:  # too long for a line of its own, wrap it as text
                self.text(("" if ok else "Check: ") + text)
                continue
            x, y = self.get_x(), self.get_y()
            if ok:
                self.set_font("ZapfDingbats", size=10)
                self.set_text_color(*rgb(results.AQUA))
                self.cell(5, 6, "4")  # ✔
            else:
                self.set_fill_color(*rgb(results.ORANGE))
                self.ellipse(x + 0.3, y + 1.3, 3.6, 3.6, style="F")
                self.set_font("Helvetica", "B", 8)
                self.set_text_color(255)
                self.set_xy(x + 0.3, y + 1.2)
                self.cell(3.6, 3.8, "!", align="C")
                self.set_xy(x + 5, y)
            self.set_font("Helvetica", size=BODY)
            self.set_text_color(0)
            self.cell(width - 5 + 7, 6, latin(text))
        self.ln(8)

    def key_numbers(self, items):
        """The best match's big numbers in a row of boxes, like the card on the page."""
        gap, height = 4, 17
        width = (self.w - self.l_margin - self.r_margin - gap * (len(items) - 1)) / len(items)
        if self.get_y() + height > self.h - self.b_margin:
            self.add_page()
        y = self.get_y()
        self.set_draw_color(200)
        self.set_fill_color(246, 247, 249)
        for i, (label, value, _) in enumerate(items):
            x = self.l_margin + i * (width + gap)
            self.rect(x, y, width, height, style="DF")
            self.set_xy(x + 3, y + 2)
            self.set_font("Helvetica", size=8)
            self.set_text_color(90)
            self.cell(width - 6, 4, latin(label))
            self.set_xy(x + 3, y + 7)
            self.set_font("Helvetica", "B", 15)
            self.set_text_color(0)
            self.cell(width - 6, 8, latin(value))
        self.set_font("Helvetica", size=BODY)
        self.set_xy(self.l_margin, y + height + 3)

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
    return bytes(build_pdf(ranking, sections, answers, names, not_included, reworded, current, unlisted).output())


def build_pdf(ranking, sections, answers, names, not_included, reworded, current=None, unlisted=()):
    """Same as make_pdf but returns the Report, so more pages can be added (the human review adds one)."""
    pdf = Report(format="letter")
    pdf.set_margins(18, 16, 18)
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 20)
    pdf.cell(0, 10, "Your PlanWise report")
    pdf.ln(10)
    pdf.set_font("Helvetica", size=SMALL)
    pdf.set_text_color(90)
    pdf.multi_cell(0, 5, latin(f"Made on {date.today():%B} {date.today().day}, {date.today().year}. Estimates from Medicare's 2026 plan data for Michigan, not price quotes. How we got them is in the appendix."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(0)

    pdf.heading("What you told us", 13)
    pdf.key_values(answers)

    plans = results.top_plans(ranking)
    best = plans[0]
    pdf.heading(("Your best match: " if best["group"] == 1 or not ranking["has_drugs"] else "Closest match: ") + best["plan_name"])
    pdf.key_numbers(results.key_numbers(best, ranking))
    pdf.check_marks(results.checks(best, ranking, names))
    if results.versus_current(ranking, current):
        pdf.text(results.versus_current(ranking, current))
    pdf.text(sections.get("Your best match", ""))
    for note in results.notes(ranking, names, not_included, unlisted):
        pdf.text("Note: " + note, SMALL)

    # one chart for all the plans, with the stars on it, so the pdf doesn't need the page's table too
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
        if results.same_every_month(months):
            pdf.text(results.same_every_month(months))
        else:
            pdf.month_chart(months)
            pdf.text(results.month_note(best), SMALL)

    pdf.heading("Before you enroll")
    pdf.text(sections.get("Questions to ask before you enroll", ""))
    pdf.text("\n".join("- " + line for line in results.ENROLL))
    pdf.text(results.DATA_YEAR_NOTE, SMALL)

    # reference material, on its own page so it doesn't read as part of the report
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, "Appendix: details and definitions")
    pdf.ln(8)
    pdf.text("Background for the report above: how we ranked the plans, where the estimates come from and what the words mean.", SMALL)

    pdf.heading("How we ranked the plans", 13)
    pdf.text("\n".join("- " + line for line in ranking["method"]), SMALL)
    pdf.heading("About these estimates", 13)
    about = results.ABOUT + (["The plain-language parts were reworded by an AI model from our estimates. "
                              "The plans, their order and all the numbers come from our estimates."] if reworded else [])
    pdf.text("\n".join("- " + line for line in about), SMALL)
    pdf.heading("What the words mean", 13)
    pdf.text("\n".join(f"- {term}: {meaning}" for term, meaning in results.GLOSSARY.items()), SMALL)
    return pdf
