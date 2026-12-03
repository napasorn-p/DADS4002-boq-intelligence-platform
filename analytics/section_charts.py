"""Matplotlib helpers used by the insight screens (no window needed)."""

TEXT, MUTED, LINE = "#1E293B", "#526077", "#DDE1E7"


def bottom_legend(fig, ax, handles=None, labels=None, ncol=6):
    """Legend in one row under the chart, then fit everything in the figure."""
    if handles is None:
        handles, labels = ax.get_legend_handles_labels()
    height = fig.get_size_inches()[1]
    if handles:
        fig.legend(handles, labels, loc="lower left", ncol=ncol, frameon=False, fontsize=9,
                   bbox_to_anchor=(0.01, 0.0))
    # a layout engine, not a one-off tight_layout: the margins are worked out again on
    # every draw, e.g. after the window resizes the figure or with a wider Thai font
    fig.set_layout_engine("tight", rect=(0, (0.38 if handles else 0.05) / height, 1, 1))


def draw_table(fig, columns, rows, title=None, widths=None, fills=None):
    """A table as a picture (PNG export of the detail tabs).

    fills: {(row index, column index): (background, text colour)} for highlighted cells.
    """
    from matplotlib.patches import Rectangle
    fills = fills or {}
    widths = widths or [1.2] * len(columns)
    top = 1 if title else 0
    height = top + len(rows) + 1
    xs = [sum(widths[:i]) for i in range(len(widths) + 1)]
    fig.set_size_inches(max(6.0, xs[-1] + 0.3), 0.3 * height + 0.3)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.axis("off")
    ax.set_xlim(-0.15, xs[-1] + 0.15)
    ax.set_ylim(height, 0)
    if title:
        ax.text(0, 0.5, title, va="center", fontsize=11, color=TEXT)
    for c, name in enumerate(columns):
        ax.text(xs[c] + 0.06, top + 0.5, str(name), va="center", fontsize=8, color=MUTED,
                weight="bold")
    ax.plot([0, xs[-1]], [top + 1, top + 1], color=LINE, linewidth=1)
    for r, row in enumerate(rows):
        y = top + 1 + r
        for c, value in enumerate(row):
            background, ink = fills.get((r, c), (None, TEXT))
            if background:
                ax.add_patch(Rectangle((xs[c] + 0.02, y + 0.06), widths[c] - 0.04, 0.88,
                                       color=background, linewidth=0))
            ax.text(xs[c] + 0.06, y + 0.5, format_value(value), va="center", fontsize=8,
                    color=ink)


def format_value(value):
    if value is None or value == "":
        return "—"
    if isinstance(value, float) or type(value).__name__ == "Decimal":
        return f"{value:,.2f}"
    return str(value)
