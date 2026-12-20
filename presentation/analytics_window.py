from typing import Callable, Dict, List, Tuple

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PyQt6.QtWidgets import QPushButton, QVBoxLayout, QWidget

from domain.models import AppCategory, DailySummary

WINDOW_WIDTH_PX = 860
WINDOW_HEIGHT_PX = 460
SECONDS_PER_MINUTE = 60.0

CATEGORY_LABELS: Dict[AppCategory, str] = {
    AppCategory.PRODUCTIVE: "Фокус",
    AppCategory.DISTRACTING: "Отвлечения",
    AppCategory.NEUTRAL: "Нейтрально",
}

CATEGORY_COLORS: Dict[AppCategory, str] = {
    AppCategory.PRODUCTIVE: "#4CAF50",
    AppCategory.DISTRACTING: "#E57373",
    AppCategory.NEUTRAL: "#90A4AE",
}


class AnalyticsWindow(QWidget):
    """Окно дневной статистики с графиками Matplotlib внутри PyQt6."""

    def __init__(self, summary_provider: Callable[[], DailySummary]) -> None:
        super().__init__()
        self._summary_provider = summary_provider
        self._figure = Figure(figsize=(9, 4.5), dpi=100)
        self._canvas = FigureCanvasQTAgg(self._figure)

        self._setup_ui()

    def show_and_refresh(self) -> None:
        """Обновить графики актуальными данными и вывести окно на передний план."""
        self.refresh_charts()
        self.show()
        self.raise_()
        self.activateWindow()

    def refresh_charts(self) -> None:
        """Запросить статистику за сегодня и перерисовать обе диаграммы."""
        summary = self._summary_provider()
        self._figure.clear()

        pie_ax = self._figure.add_subplot(1, 2, 1)
        bar_ax = self._figure.add_subplot(1, 2, 2)

        self._render_category_donut(pie_ax, summary)
        self._render_top_sources_bar(bar_ax, summary.top_sources)

        self._figure.tight_layout()
        self._canvas.draw()

    def _setup_ui(self) -> None:
        self.setWindowTitle("Статистика продуктивности за сегодня")
        self.resize(WINDOW_WIDTH_PX, WINDOW_HEIGHT_PX)

        refresh_button = QPushButton("Обновить статистику", self)
        refresh_button.clicked.connect(self.refresh_charts)

        layout = QVBoxLayout(self)
        layout.addWidget(self._canvas)
        layout.addWidget(refresh_button)

    def _render_category_donut(self, ax, summary: DailySummary) -> None:
        ax.set_title(
            f"Баланс дня ({summary.target_date.strftime('%d.%m.%Y')})")

        values: List[float] = []
        labels: List[str] = []
        colors: List[str] = []

        for category, seconds in summary.seconds_by_category.items():
            if seconds > 0:
                values.append(seconds / SECONDS_PER_MINUTE)
                labels.append(CATEGORY_LABELS[category])
                colors.append(CATEGORY_COLORS[category])

        if not values:
            ax.text(0.5, 0.5, "Нет данных за сегодня",
                    ha="center", va="center")
            ax.axis("off")
            return

        ax.pie(
            values,
            labels=labels,
            colors=colors,
            autopct="%1.0f%%",
            startangle=90,
            wedgeprops={"width": 0.45},
        )

    def _render_top_sources_bar(
        self,
        ax,
        top_sources: List[Tuple[str, int]],
    ) -> None:
        ax.set_title("Топ-5 приложений и сайтов (мин)")

        if not top_sources:
            ax.text(0.5, 0.5, "Активность пока не записана",
                    ha="center", va="center")
            ax.axis("off")
            return

        # Разворачиваем порядок, чтобы лидер был вверху горизонтального графика
        names = [name for name, _ in reversed(top_sources)]
        minutes = [sec / SECONDS_PER_MINUTE for _,
                   sec in reversed(top_sources)]

        ax.barh(names, minutes, color="#5C6BC0")
        ax.set_xlabel("Минуты")
        ax.grid(axis="x", linestyle="--", alpha=0.4)
