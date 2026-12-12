"""Texto orientativo da aba Monetário (M2)."""

from __future__ import annotations

from typing import Any

Widget = Any
TkModule = Any
TEXT_WIDTH = 29

ORIENTATION_SECTIONS = (
    (
        "Objetivo",
        (
            "Acompanhar a evolução mensal do agregado monetário M2 e a "
            "expansão da liquidez da economia brasileira."
        ),
    ),
    (
        "Responde a pergunta",
        (
            "Como está a expansão monetária medida pelo M2 e qual o ritmo "
            "recente em relação a 12 meses atrás?"
        ),
    ),
    (
        "Indicadores envolvidos",
        (
            "Série mensal oficial BCB SGS 27810, com fallback na SGS 27842, "
            "em milhares de reais e exibida em R$ trilhões. Indicadores: "
            "nível atual, variação de 12 meses (YoY), variação mensal (MoM) "
            "e acumulado da janela. O checkbox base 100 normaliza a série "
            "para 100 no primeiro ponto da janela."
        ),
    ),
    (
        "Como interpretar",
        (
            "A linha principal mostra o nível nominal do M2; a linha "
            "tracejada mostra a variação de 12 meses no eixo secundário. "
            "Janelas de 6 meses a 10 anos mudam apenas o recorte exibido. "
            "A série é mensal e pode ficar defasada em relação ao mês "
            "corrente; o status informa a data do último dado. O sinal é "
            "informativo, não é recomendação de investimento."
        ),
    ),
)


def build_m2_orientation(
    parent: Widget, tk: TkModule, ttk: TkModule
) -> Widget:
    """Build a read-only text box describing the M2 tab."""
    frame = ttk.Frame(parent, padding=(8, 6))
    text = tk.Text(
        frame,
        wrap=tk.WORD,
        width=TEXT_WIDTH,
        state=tk.DISABLED,
        font=("TkDefaultFont", 9),
        padx=6,
        pady=6,
    )
    text.tag_configure("section", font=("TkDefaultFont", 9, "bold"))
    scrollbar = ttk.Scrollbar(
        frame, orient=tk.VERTICAL, command=text.yview
    )
    text.configure(yscrollcommand=scrollbar.set)
    text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    text.configure(state=tk.NORMAL)
    for index, (title, body) in enumerate(ORIENTATION_SECTIONS):
        if index:
            text.insert(tk.END, "\n\n")
        text.insert(tk.END, f"{title}:", "section")
        text.insert(tk.END, f"\n{body}")
    text.configure(state=tk.DISABLED)
    return frame


__all__ = [
    "ORIENTATION_SECTIONS",
    "TEXT_WIDTH",
    "build_m2_orientation",
]
