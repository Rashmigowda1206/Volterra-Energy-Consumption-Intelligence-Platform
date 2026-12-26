from __future__ import annotations

import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Anomaly, Building, Device, DeviceReading, Forecast, Recommendation, Report
from app.services.analytics_service import get_building_comparison, get_dashboard_overview, get_full_analytics


settings = get_settings()


def _collect_report_data(
    db: Session,
    report_type: str,
    origin_type: str,
    building_id: Optional[int],
    date_range: str,
) -> tuple[dict[str, Any], Any, str]:
    import pandas as pd
    overview = get_dashboard_overview(db, origin_type=origin_type, building_id=building_id, date_range=date_range)
    kpis = overview["kpis"]
    summary = {
        "report_type": report_type,
        "origin_type": origin_type,
        "date_range": date_range,
        "total_kwh": kpis["total_kwh"],
        "avg_daily_kwh": kpis["avg_daily_kwh"],
        "peak_demand_kw": kpis["peak_demand_kw"],
        "efficiency_score": kpis["efficiency_score"],
        "active_devices": kpis["active_devices"],
        "total_devices": kpis["total_devices"],
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    }

    if report_type in {"daily", "weekly", "monthly"}:
        analytics = get_full_analytics(db, origin_type=origin_type, building_id=building_id)
        rows = analytics.get(report_type, []) if analytics.get("has_data") else []
        df = pd.DataFrame(rows) if rows else pd.DataFrame(columns=["period", "kwh", "avg_kw"])
        chart_title = f"{report_type.title()} Energy Consumption (kWh)"
    elif report_type == "building_comparison":
        comp = get_building_comparison(db, origin_type=origin_type)
        df = pd.DataFrame(comp["buildings"])
        chart_title = "Building Energy Comparison (kWh)"
    elif report_type == "device_consumption":
        stmt = select(Device)
        if building_id is not None:
            stmt = stmt.where(Device.building_id == building_id)
        devs = db.execute(stmt).scalars().all()
        rows = []
        for d in devs:
            r_rows = db.execute(select(DeviceReading).where(DeviceReading.device_id == d.id).limit(5000)).scalars().all()
            tot_kwh = sum(r.energy_kwh for r in r_rows)
            peak_kw = max((r.active_power_w / 1000.0 for r in r_rows), default=0.0)
            rows.append(
                {
                    "device_code": d.device_code,
                    "name": d.name,
                    "category": d.category,
                    "origin": d.data_origin,
                    "status": d.connection_status,
                    "total_kwh": round(tot_kwh, 3),
                    "peak_kw": round(peak_kw, 3),
                }
            )
        df = pd.DataFrame(rows)
        chart_title = "Device-Level Consumption (kWh)"
    elif report_type in {"anomaly", "energy_wastage"}:
        stmt = select(Anomaly).order_by(desc(Anomaly.detected_at)).limit(200)
        if building_id is not None:
            stmt = stmt.where(Anomaly.building_id == building_id)
        if origin_type != "ALL":
            stmt = stmt.where(Anomaly.origin_type == origin_type)
        anoms = db.execute(stmt).scalars().all()
        df = pd.DataFrame(
            [
                {
                    "anomaly_code": a.anomaly_code,
                    "timestamp": a.reading_timestamp.isoformat(),
                    "origin": a.origin_type,
                    "observed_kw": a.observed_value,
                    "expected_kw": a.expected_value,
                    "deviation_pct": a.deviation_pct,
                    "severity": a.severity,
                    "method": a.detection_method,
                    "status": a.status,
                }
                for a in anoms
            ]
        )
        chart_title = "Detected Anomalies & Wastage Events"
    elif report_type == "forecast":
        fcs = db.execute(select(Forecast).order_by(Forecast.forecast_timestamp).limit(168)).scalars().all()
        df = pd.DataFrame(
            [
                {
                    "forecast_timestamp": f.forecast_timestamp.isoformat(),
                    "horizon": f.horizon,
                    "predicted_kwh": f.predicted_kwh,
                    "lower_bound_kwh": f.lower_bound_kwh,
                    "upper_bound_kwh": f.upper_bound_kwh,
                }
                for f in fcs
            ]
        )
        chart_title = "Forecasted Electricity Demand (kWh)"
    else:  # efficiency
        recs = db.execute(select(Recommendation).order_by(desc(Recommendation.created_at))).scalars().all()
        df = pd.DataFrame(
            [
                {
                    "title": r.title,
                    "category": r.category,
                    "priority": r.priority,
                    "est_kwh_savings_monthly": r.estimated_kwh_savings_monthly,
                    "est_cost_savings_monthly": r.estimated_cost_savings_monthly,
                    "status": r.status,
                }
                for r in recs
            ]
        )
        chart_title = "Estimated Efficiency Savings Opportunities"

    return summary, df, chart_title


def _render_chart_png(df: Any, title: str) -> Optional[io.BytesIO]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import pandas as pd

    if df.empty or len(df.columns) < 2:
        return None
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    if not numeric_cols:
        return None

    y_col = numeric_cols[0]
    x_col = df.columns[0]
    plot_df = df.head(20)

    fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=130)
    fig.patch.set_facecolor("#131827")
    ax.set_facecolor("#0D101B")
    labels = [str(v)[:16] for v in plot_df[x_col]]
    vals = plot_df[y_col].fillna(0).astype(float).tolist()
    ax.bar(range(len(labels)), vals, color="#3B82F6", edgecolor="#22D3EE", linewidth=0.6)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=35, ha="right", fontsize=7, color="#94A3B8")
    ax.tick_params(axis="y", colors="#94A3B8", labelsize=8)
    ax.set_title(title, color="#F8FAFC", fontsize=10, fontweight="bold")
    ax.set_ylabel(y_col, color="#94A3B8", fontsize=8)
    for spine in ax.spines.values():
        spine.set_color("#252D40")
    plt.tight_layout()

    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def generate_report_file(
    db: Session,
    title: str,
    report_type: str,
    export_format: str,
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    date_range: str = "all",
    generated_by: Optional[int] = None,
) -> Report:
    import pandas as pd
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    settings.ensure_directories()
    summary, df, chart_title = _collect_report_data(db, report_type, origin_type, building_id, date_range)

    fname = f"volterra_{report_type}_{uuid.uuid4().hex[:8]}.{export_format}"
    out_path = settings.REPORTS_DIR / fname

    if export_format == "csv":
        # Prepend summary header comments + data table
        df.to_csv(out_path, index=False)
    elif export_format == "xlsx":
        wb = Workbook()
        ws_sum = wb.active
        ws_sum.title = "Executive Summary"
        ws_sum.append(["VOLTERRA – Energy Consumption Intelligence Report", ""])
        ws_sum["A1"].font = Font(bold=True, size=14)
        ws_sum.append(["Title", title])
        for k, v in summary.items():
            ws_sum.append([k.replace("_", " ").title(), str(v)])

        ws_data = wb.create_sheet("Data")
        if not df.empty:
            headers = list(df.columns)
            ws_data.append(headers)
            fill = PatternFill(start_color="191F31", end_color="191F31", fill_type="solid")
            for cell in ws_data[1]:
                cell.font = Font(bold=True, color="F8FAFC")
                cell.fill = fill
            for row in df.itertuples(index=False):
                ws_data.append([None if pd.isna(x) else x for x in row])
        else:
            ws_data.append(["Notice"])
            ws_data.append(["No matching records found for selected filters."])
        wb.save(out_path)
    else:  # pdf
        doc = SimpleDocTemplate(str(out_path), pagesize=letter, topMargin=36, bottomMargin=36)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f"<b>VOLTERRA – {title}</b>", styles["Title"]),
            Paragraph(
                f"Report Type: {report_type.replace('_', ' ').title()} | Origin Filter: {origin_type} | "
                f"Range: {date_range} | Generated (UTC): {summary['generated_at_utc']}",
                styles["Normal"],
            ),
            Spacer(1, 12),
        ]

        kpi_table_data = [
            ["Metric", "Value", "Metric", "Value"],
            ["Total Energy (kWh)", f"{summary['total_kwh']}", "Avg Daily (kWh)", f"{summary['avg_daily_kwh']}"],
            ["Peak Demand (kW)", f"{summary['peak_demand_kw']}", "Efficiency Score", f"{summary['efficiency_score'] or 'N/A'}"],
            ["Active Devices", f"{summary['active_devices']} / {summary['total_devices']}", "Data Mode", origin_type],
        ]
        kpi_tbl = Table(kpi_table_data, colWidths=[125, 115, 125, 115])
        kpi_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#191F31")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                ]
            )
        )
        story.extend([kpi_tbl, Spacer(1, 14)])

        chart_buf = _render_chart_png(df, chart_title)
        if chart_buf is not None:
            story.extend([RLImage(chart_buf, width=480, height=186), Spacer(1, 14)])

        if not df.empty:
            cols = list(df.columns)[:7]
            table_rows = [cols]
            for _, row in df.head(30).iterrows():
                table_rows.append([str(row[c])[:24] if not pd.isna(row[c]) else "-" for c in cols])
            data_tbl = Table(table_rows, repeatRows=1)
            data_tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#131827")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                    ]
                )
            )
            story.append(data_tbl)
        else:
            story.append(Paragraph("No records matched the selected filters at report generation time.", styles["Normal"]))

        doc.build(story)

    size_bytes = out_path.stat().st_size if out_path.exists() else 0
    rep = Report(
        title=title,
        report_type=report_type,
        export_format=export_format,
        file_path=str(out_path),
        file_size_bytes=size_bytes,
        filters_json={"origin_type": origin_type, "building_id": building_id, "date_range": date_range},
        summary_json=summary,
        origin_type=origin_type,
        generated_by=generated_by,
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return rep
