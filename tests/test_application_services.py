"""Testes headless dos serviços de aplicação compartilhados por GUI e CLI."""

from unittest import mock

import pytest

from b3_selic_pre.application.analyze import CurvaJurosConfig, EvolutionConfig
from b3_selic_pre.application.cli_services import (
    PrecomputedAnalysis,
    build_analysis_text,
    build_evolution_text,
    build_export_artifacts,
)
from b3_selic_pre.application.formatting import format_detailed_evolution_csv
from b3_selic_pre.application.use_cases import (
    FutureQueryDateError,
    OldQueryDateError,
    build_export_text,
    build_rates_table,
    create_shortcut_with_message,
    days_ago,
    evolution_dates,
    nearest_business_day,
    rate_statistics,
    resolve_reference_date,
    validate_date_not_future,
    validate_download_window,
    validate_query_date,
)
from b3_selic_pre.domain.models import RateRecord


def _records(*rates):
    return [
        RateRecord(day252=i + 1, day360=(i + 1) * 30, rate=str(rate).replace(".", ","))
        for i, rate in enumerate(rates)
    ]


class TestQueryDateValidation:
    def test_accepts_valid_date(self):
        assert validate_query_date("2026-06-10", today="2026-06-17") == "2026-06-10"

    def test_rejects_invalid_format(self):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            validate_query_date("10/06/2026", today="2026-06-17")

    def test_rejects_future_date(self):
        with pytest.raises(FutureQueryDateError, match="Data futura"):
            validate_query_date("2026-06-18", today="2026-06-17")

    def test_rejects_date_older_than_window(self):
        with pytest.raises(OldQueryDateError, match="Data muito antiga"):
            validate_query_date("2026-05-01", today="2026-06-17")

    def test_accepts_boundary_of_window(self):
        assert validate_query_date("2026-05-18", today="2026-06-17") == "2026-05-18"

    def test_date_not_future_accepts_old_date_without_window(self):
        assert (
            validate_date_not_future("2020-01-02", today="2026-06-17")
            == "2020-01-02"
        )

    def test_date_not_future_rejects_invalid_and_future_dates(self):
        with pytest.raises(ValueError, match="YYYY-MM-DD"):
            validate_date_not_future("10/06/2026", today="2026-06-17")
        with pytest.raises(FutureQueryDateError, match="Data futura"):
            validate_date_not_future("2026-06-18", today="2026-06-17")

    def test_download_window_checks_boundary_and_rejects_old_dates(self):
        assert (
            validate_download_window("2026-05-18", today="2026-06-17")
            == "2026-05-18"
        )
        with pytest.raises(OldQueryDateError, match="Data muito antiga"):
            validate_download_window("2026-05-17", today="2026-06-17")
        with pytest.raises(OldQueryDateError, match="Data muito antiga"):
            validate_download_window("2020-01-02", today="2026-06-17")


class TestCalendarHelpers:
    def test_nearest_business_day_retreats_from_weekend(self):
        assert nearest_business_day("2026-06-14") == "2026-06-12"

    def test_nearest_business_day_keeps_weekday(self):
        assert nearest_business_day("2026-06-15") == "2026-06-15"

    def test_nearest_business_day_rejects_invalid_date(self):
        with pytest.raises(ValueError):
            nearest_business_day("14/06/2026")

    def test_days_ago(self):
        assert days_ago("2026-06-17", 0) == "2026-06-17"
        assert days_ago("2026-06-17", 7) == "2026-06-10"
        assert days_ago("2026-06-17", 28) == "2026-05-20"

    def test_evolution_dates_uses_configured_window(self):
        assert evolution_dates("2026-06-17") == [
            "2026-05-20",
            "2026-05-27",
            "2026-06-03",
            "2026-06-10",
            "2026-06-17",
        ]


class TestRateStatistics:
    def test_empty_returns_none(self):
        assert rate_statistics([]) is None

    def test_min_and_max(self):
        stats = rate_statistics(_records(14.5, 15.25, 13.75))
        assert stats is not None
        assert stats.min_rate == 13.75
        assert stats.max_rate == 15.25


class TestExportServices:
    def test_rates_table_raw(self):
        text = build_rates_table(_records(14.5))
        assert text == 'DU252,DC365,TAXA\n1,30,"14,5"\n'

    def test_rates_table_yearly(self):
        text = build_rates_table(_records(14.5), yearly=True)
        assert text == "ANO,MENOR_TAXA,MAIOR_TAXA\n0,\"14,50\",\"14,50\"\n"

    def test_export_text_none_without_data(self):
        assert build_export_text([]) is None

    def test_export_text_raw(self):
        records = _records(14.5)
        assert build_export_text(records) == build_rates_table(records)

    def test_export_text_consolidated(self):
        records = _records(14.5)
        assert build_export_text(records, view_mode="consolidated") == build_rates_table(
            records, yearly=True
        )

    def test_export_text_evolution_uses_historical_data(self):
        records = _records(14.5)
        historical = {"2026-06-10": records, "2026-06-17": records}
        text = build_export_text(
            records,
            historical_data=historical,
            evolution_active=True,
        )
        assert text is not None
        assert text.startswith("DATA;ANO;TAXA_MEDIA\n")
        assert "2026-06-17;0;14.50" in text

    def test_export_text_evolution_without_history_falls_back(self):
        records = _records(14.5)
        assert build_export_text(
            records, historical_data=None, evolution_active=True
        ) == build_rates_table(records)


class TestDetailedEvolutionCsv:
    def test_orders_by_date_and_day_util(self):
        historical = {
            "2026-06-17": [
                RateRecord(day252=2, day360=60, rate="14,6"),
                RateRecord(day252=1, day360=1, rate="14,5"),
            ],
            "2026-06-10": [
                RateRecord(day252=1, day360=1, rate="14,4"),
            ],
        }

        text = format_detailed_evolution_csv(historical)

        assert text == (
            "DATA;DU252;DC365;TAXA\n"
            "2026-06-10;1;1;14,4\n"
            "2026-06-17;1;1;14,5\n"
            "2026-06-17;2;60;14,6\n"
        )


class TestCliServices:
    def test_build_analysis_text_without_records_is_empty(self):
        assert build_analysis_text([]) == ""

    def test_build_analysis_text_uses_configuration(self):
        records = _records(14.5, 15.0)
        config = CurvaJurosConfig.from_mapping({"expected_inflation": 4.0})

        text = build_analysis_text(records, config=config)

        assert "Nível Nominal" in text
        assert "juro real: 10.50%" in text

    def test_build_evolution_text_without_previous_is_empty(self):
        records = _records(14.5)
        assert build_evolution_text(records, []) == ""

    def test_build_evolution_text_contains_regime(self):
        current = _records(14.5, 15.0)
        previous = _records(14.4, 14.9)

        text = build_evolution_text(current, previous)

        assert "Regime" in text

    def test_build_export_artifacts_selects_all_contents(self):
        records = _records(14.5, 15.0)
        historical = {
            "2026-06-10": _records(14.4, 14.9),
            "2026-06-17": records,
        }

        artifacts = build_export_artifacts(
            records,
            historical_data=historical,
            curva="ambas",
            include_analise=True,
            log_text="log line\n",
        )

        assert [artifact.name for artifact in artifacts] == [
            "curva-curta.csv",
            "curva-longa.csv",
            "analise.txt",
            "b3-selic-pre.log",
        ]
        assert "DATA;DU252;DC365;TAXA" in artifacts[0].content
        assert "DATA;ANO;TAXA_MEDIA" in artifacts[1].content
        assert "Análise da Curva" in artifacts[2].content
        assert "Evolução da Curva" in artifacts[2].content
        assert artifacts[3].content == "log line\n"

    def test_build_export_artifacts_without_data_returns_nothing(self):
        artifacts = build_export_artifacts(
            [],
            historical_data=None,
            curva="ambas",
            include_analise=True,
            log_text=None,
        )

        assert artifacts == []


class TestReferenceDateResolution:
    def test_explicit_date(self):
        assert resolve_reference_date("2026-06-10") == "2026-06-10"

    def test_today_flag(self):
        with mock.patch(
            "b3_selic_pre.application.use_cases.default_reference_date",
            return_value="2026-06-17",
        ):
            assert resolve_reference_date(None, use_today=True) == "2026-06-17"

    def test_defaults_to_current_date(self):
        with mock.patch(
            "b3_selic_pre.application.use_cases.default_reference_date",
            return_value="2026-06-17",
        ):
            assert resolve_reference_date() == "2026-06-17"


class TestShortcutService:
    def test_calls_creator_and_returns_message(self):
        creator = mock.Mock()
        message = create_shortcut_with_message(creator)
        creator.assert_called_once_with()
        assert message == "Atalho criado em ~/Desktop/ e ~/.local/share/applications/."


class TestConfigFromMapping:
    def test_curva_juros_defaults(self):
        config = CurvaJurosConfig.from_mapping()
        assert config.expected_inflation == 3.0
        assert config.evolucao.movement_threshold_bps == 5.0

    def test_curva_juros_overrides(self):
        config = CurvaJurosConfig.from_mapping(
            {
                "expected_inflation": 4.0,
                "faixas_nominais": [5.0, 8.0, 10.0, 12.0],
                "stability_window": 3,
            },
            {"movement_threshold_bps": 10.0},
        )
        assert config.expected_inflation == 4.0
        assert config.faixas_nominais == [5.0, 8.0, 10.0, 12.0]
        assert config.stability_window == 3
        assert config.evolucao.movement_threshold_bps == 10.0

    def test_evolution_config_from_mapping(self):
        config = EvolutionConfig.from_mapping({"weak_max": 12.0})
        assert config.weak_max == 12.0
        assert config.moderate_max == 30.0


class TestCurveLongaAnalysis:
    def _multi_year(self):
        return [
            RateRecord(day252=1, day360=1, rate="10,00"),
            RateRecord(day252=2, day360=2, rate="14,00"),
            RateRecord(day252=3, day360=366, rate="20,00"),
            RateRecord(day252=4, day360=367, rate="22,00"),
        ]

    def test_to_curve_longa_uses_yearly_averages(self):
        from b3_selic_pre.application.use_cases import to_curve_longa

        result = to_curve_longa(self._multi_year())

        assert [(r.day252, r.day360, r.rate) for r in result] == [
            (0, 0, "12,00"),
            (252, 365, "21,00"),
        ]

    def test_to_curve_longa_historical_keeps_empty_dates(self):
        from b3_selic_pre.application.use_cases import (
            to_curve_longa_historical,
        )

        result = to_curve_longa_historical(
            {"2026-06-10": self._multi_year(), "2026-06-17": []}
        )

        assert [r.rate for r in result["2026-06-10"]] == ["12,00", "21,00"]
        assert result["2026-06-17"] == []

    def test_analysis_longa_uses_yearly_slope(self):
        records = self._multi_year()

        curta = build_analysis_text(records)
        longa = build_analysis_text(records, curva="longa")

        assert "1200 bps" in curta
        assert "900 bps" in longa

    def test_precomputed_analysis_is_not_reused_across_curves(self):
        records = self._multi_year()
        precomputed = PrecomputedAnalysis(curva="curta", texto="PRE")

        assert (
            build_analysis_text(
                records, curva="curta", precomputed=precomputed
            )
            == "PRE"
        )
        longa = build_analysis_text(
            records, curva="longa", precomputed=precomputed
        )
        assert longa != "PRE"
        assert "900 bps" in longa

    def test_export_artifacts_support_analise_curva(self):
        records = self._multi_year()
        historical = {
            "2026-06-10": records,
            "2026-06-17": records,
        }

        artifacts = build_export_artifacts(
            records,
            historical_data=historical,
            include_analise=True,
            analise_curva="longa",
        )

        analysis = next(a for a in artifacts if a.name == "analise.txt")
        assert "Curva Longa" in analysis.content
        assert "900 bps" in analysis.content

    def test_evolution_text_longa_uses_averages(self):
        current = self._multi_year()
        previous = [
            RateRecord(day252=1, day360=1, rate="9,00"),
            RateRecord(day252=2, day360=2, rate="13,00"),
            RateRecord(day252=3, day360=366, rate="19,00"),
            RateRecord(day252=4, day360=367, rate="21,00"),
        ]

        text = build_evolution_text(current, previous, curva="longa")

        assert "Regime" in text
        assert "100 bps" in text
