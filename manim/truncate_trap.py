"""Optional Manim (open-source, 3Blue1Brown engine) equivalent scene.

NOT in the daily pipeline: `pip install manim` compiles pycairo and needs
system cairo/pango; measured >100s locally and unreliable in GitHub Actions
without apt steps (workflow files are not editable by the Muse GitHub App).
Use on a provisioned renderer:  manim render -qm manim/truncate_trap.py TruncateTrap
The production engine is renderers/real_visuals.py (real DuckDB execution).
"""
from manim import DOWN, FadeOut, Scene, Table, Text, Transform, Write


class TruncateTrap(Scene):
    def construct(self):
        title = Text("TRUNCATE TRAP", weight="BOLD").to_edge(UP := 3)
        table = Table([["Aarav", "90,000"], ["Diya", "60,000"],
                       ["Kabir", "75,000"]],
                      col_labels=[Text("name"), Text("salary")])
        self.play(Write(title), table.create())
        code = Text("BEGIN; TRUNCATE TABLE employees;", font="Monospace")
        code.next_to(table, DOWN)
        self.play(Write(code))
        self.play(*[FadeOut(r, shift=DOWN) for r in table.get_rows()])
        self.play(Write(Text("ROLLBACK — all 3 restored", color="GREEN")))
        self.play(Transform(table, Table([["Aarav", "90,000"],
                                          ["Diya", "60,000"],
                                          ["Kabir", "75,000"]])))
