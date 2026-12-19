"""Mixin de desenho e atualização dos gráficos da aplicação."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from b3_selic_pre.application.evolution_sampling import (
    normalize_sampling,
    normalize_window,
)
from b3_selic_pre.application.use_cases import nearest_business_day
from b3_selic_pre.presentation.charts import (
    render_3d_evolution,
    render_chart,
    render_curve_evolution,
    render_detailed_evolution,
)
from b3_selic_pre.presentation.evolution_display import (
    build_evolution_display_data,
)
from b3_selic_pre.presentation.view_model import ChartMode, GuiViewModel

App = Any


class ChartMixin:
    """Gerencia o redesenho dos gráficos e os estados de visualização."""

    def _view_model(self: App) -> GuiViewModel:
        """Monta o view-model headless a partir do estado atual da janela."""
        return GuiViewModel(
            records=self.records,
            historical_data=self.historical_data,
            view_mode=self.view_var.get(),
            evolution_active=self.evolution_var.get(),
            show_3d=self.var_3d.get(),
            reference_date=self.date_var.get().strip(),
        )

    def _update_stats(self: App) -> None:
        """Atualiza o rótulo de estatísticas com a data e as taxas extremas."""
        self.stats_label.configure(text=self._view_model().stats_text)

    def _update_button_states(self: App) -> None:
        """Habilita ou desabilita os botões conforme os dados disponíveis."""
        controls = self._view_model().controls
        copy_state = self.tk.NORMAL if controls.copy_enabled else self.tk.DISABLED
        self.data_button.configure(state=copy_state)
        self.copy_toolbar_btn.configure(state=copy_state)
        view_state = self.tk.NORMAL if controls.view_enabled else self.tk.DISABLED
        self.view_consolidated_rb.configure(state=view_state)
        self.view_raw_rb.configure(state=view_state)
        self.evolution_cb.configure(state=view_state)
        three_d_state = (
            self.tk.NORMAL if controls.three_d_enabled else self.tk.DISABLED
        )
        self.cb_3d.configure(state=three_d_state)
        analysis_state = self.tk.NORMAL if controls.analysis_enabled else self.tk.DISABLED
        self.sidebar_cb.configure(state=analysis_state)
        evolution_state = (
            "readonly"
            if controls.evolution_enabled and self.evolution_var.get()
            else "disabled"
        )
        self.window_combo.configure(state=evolution_state)
        self.sampling_combo.configure(state=evolution_state)

    def _resolve_sampling_date(self: App, value: str) -> str:
        """Resolve uma data de alvo da amostragem com o calendário vigente."""
        resolution = self._calendar_resolution(value)
        if resolution is not None:
            return resolution.data_resolvida
        return nearest_business_day(value)

    def _evolution_display_data(self: App) -> dict[str, list]:
        """Monta o subconjunto de curvas exibido pela seleção de cache."""
        historical = self.historical_data
        if not historical:
            return {}
        base_date = (
            getattr(self, "_last_reference_date", "")
            or self.date_var.get().strip()
            or max(historical)
        )
        cached_dates: list[str] = []
        read_cached_rates = lambda _dates: {}

        def _read(dates: list[str]) -> dict[str, list]:
            try:
                return read_cached_rates(dates) or {}
            except Exception:
                return {}

        client = self._client
        if client is not None:
            dates_loader = getattr(client, "cached_rate_dates", None)
            rates_loader = getattr(client, "read_cached_rates", None)
            if callable(dates_loader) and callable(rates_loader):
                try:
                    cached_dates = dates_loader() or []
                except Exception:
                    cached_dates = []
                read_cached_rates = rates_loader
        return build_evolution_display_data(
            base_date,
            self.window_var.get(),
            self.sampling_var.get(),
            historical,
            cached_dates,
            _read,
            resolve_business_day=self._resolve_sampling_date,
        )

    def _on_evolution_option_change(self: App, _event: object = None) -> None:
        """Persist the evolution window/sampling selection and redraw."""
        window = normalize_window(self.window_var.get())
        sampling = normalize_sampling(self.sampling_var.get())
        self.window_var.set(window)
        self.sampling_var.set(sampling)
        self.settings["evolution_window"] = window
        self.settings["evolution_sampling"] = sampling
        if self.evolution_var.get():
            self._redraw_chart()

    def _redraw_chart(self: App) -> None:
        """Redesenha o gráfico conforme o modo calculado pelo view-model."""
        mode = self._view_model().chart_mode
        evolution_modes = (
            ChartMode.EVOLUTION_3D_CONSOLIDATED,
            ChartMode.EVOLUTION_3D_DETAILED,
            ChartMode.EVOLUTION_CURVE,
            ChartMode.EVOLUTION_DETAILED,
        )
        display_data = (
            self._evolution_display_data()
            if mode in evolution_modes
            else self.historical_data
        )
        if mode == ChartMode.EVOLUTION_3D_CONSOLIDATED:
            render_3d_evolution(self.figure, display_data, consolidated=True)
            self.figure.gca().set_title(
                "Evolução 3D da Curva Longa (SELIC Pré)", fontsize=14, y=1.06,
                ha="center")
        elif mode == ChartMode.EVOLUTION_3D_DETAILED:
            render_3d_evolution(self.figure, display_data, consolidated=False)
            self.figure.gca().set_title(
                "Evolução 3D da Curva Curta (SELIC Pré)", fontsize=14, y=1.06,
                ha="center")
        elif mode == ChartMode.EVOLUTION_CURVE:
            render_curve_evolution(self.figure, display_data)
            self.figure.gca().set_title(
                "Evolução da Curva Longa (SELIC Pré)", fontsize=14, y=0.92)
        elif mode == ChartMode.EVOLUTION_DETAILED:
            render_detailed_evolution(self.figure, display_data)
            self.figure.gca().set_title(
                "Evolução da Curva Curta (SELIC Pré)", fontsize=14, y=0.92)
        elif mode == ChartMode.CONSOLIDATED:
            render_chart(self.figure, self.records, consolidated=True)
            self.figure.gca().set_title(
                "Curva Longa (SELIC Pré)", fontsize=14, y=0.92)
        else:
            render_chart(self.figure, self.records, consolidated=False)
            self.figure.gca().set_title(
                "Curva Curta (SELIC Pré)", fontsize=14, y=0.92)
        self.canvas.draw_idle()
        self._update_analysis()

    def toggle_view(self: App) -> None:
        """Alterna entre as visualizações de curva curta e curva longa."""
        self.settings["view_mode"] = self.view_var.get()
        self._redraw_chart()

    def toggle_evolution(self: App) -> None:
        """Ativa ou desativa o modo de evolução da curva."""
        self.settings["evolution"] = self.evolution_var.get()
        if not self.evolution_var.get():
            self.var_3d.set(False)
            self.settings["show_3d"] = False
            self.cb_3d.configure(state=self.tk.DISABLED)
            self._redraw_chart()
            self._update_button_states()
            return
        self._update_button_states()
        view_model = self._view_model()
        self.cb_3d.configure(
            state=self.tk.NORMAL
            if view_model.has_historical
            else self.tk.DISABLED
        )
        if self.historical_data and view_model.has_historical:
            self._redraw_chart()
            return
        today = datetime.now(UTC).date().isoformat()
        resolution = self._calendar_resolution(today)
        if resolution is not None:
            today = resolution.data_resolvida
        else:
            today = nearest_business_day(today)
        if self.date_var.get().strip() != today:
            self.date_var.set(today)
        self._fetch_historical_rates(today)
