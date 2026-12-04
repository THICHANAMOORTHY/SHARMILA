from __future__ import annotations

import csv
import io
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.analytics.engine import summarize_telemetry_window
from app.core.config import get_settings
from app.ml.service import compute_maintenance_advisory, model_registry
from app.models.entities import (
    Alert,
    Battery,
    BatteryMetric,
    LifecycleEvent,
    MLPrediction,
    MaintenanceRecord,
    RecyclingRecord,
    Report,
    SecondLifeAssessment,
    Telemetry,
)

REPORT_TITLES = {
    "battery_specification": "Battery Specification Report",
    "digital_battery_passport": "Digital Battery Passport Report",
    "daily_monitoring": "Daily Battery Monitoring Report",
    "battery_health": "Battery Health Report",
    "energy_consumption": "Energy Consumption Report",
    "ai_prediction": "AI Prediction Report",
    "predictive_maintenance": "Predictive Maintenance Report",
    "lifecycle_history": "Lifecycle History Report",
    "maintenance_inspection": "Maintenance Inspection Report",
    "second_life_assessment": "Second-Life Assessment Report",
    "recycling": "Battery Recycling Report",
    "complete_lifecycle": "Complete Battery Lifecycle Report",
}


def _generate_telemetry_chart_png(points: List[Telemetry], out_path: Path) -> Optional[Path]:
    if len(points) < 2:
        return None
    ordered = sorted(points, key=lambda p: p.timestamp)
    xs = list(range(len(ordered)))
    vs = [p.voltage_v if p.voltage_v is not None else float("nan") for p in ordered]
    ts = [p.battery_temperature_c if p.battery_temperature_c is not None else float("nan") for p in ordered]

    fig, ax1 = plt.subplots(figsize=(6.8, 2.5), dpi=140)
    ax1.plot(xs, vs, color="#16A34A", linewidth=1.6, label="Voltage (V)")
    ax1.set_ylabel("Voltage (V)", color="#16A34A", fontsize=8)
    ax1.set_xlabel("Sample Index (Chronological)", fontsize=8)
    ax1.tick_params(axis="both", labelsize=7)
    ax1.grid(True, alpha=0.25)

    ax2 = ax1.twinx()
    ax2.plot(xs, ts, color="#0284C7", linewidth=1.3, linestyle="--", label="Temp (C)")
    ax2.set_ylabel("Temp (C)", color="#0284C7", fontsize=8)
    ax2.tick_params(axis="y", labelsize=7)

    plt.title("Telemetry Trend (Voltage & Battery Temperature)", fontsize=9)
    plt.tight_layout()
    fig.savefig(out_path, format="png")
    plt.close(fig)
    return out_path


def _add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.2 * cm, f"BatteryChain AI  |  Page {doc.page}")
    canvas.restoreState()


def generate_report_file(
    db: Session,
    report_type: str,
    file_format: str,
    generated_by_id: uuid.UUID,
    battery: Optional[Battery],
    data_source: str = "all",
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None,
) -> Report:
    settings = get_settings()
    reports_dir = Path(settings.REPORTS_DIRECTORY).resolve()
    reports_dir.mkdir(parents=True, exist_ok=True)

    report_id = uuid.uuid4()
    ts_str = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    code_slug = battery.battery_code if battery else "FLEET"
    ext = "csv" if file_format == "csv" else "pdf"
    filename = f"{report_type}_{code_slug}_{ts_str}_{str(report_id)[:8]}.{ext}"
    out_path = reports_dir / filename

    # Query relevant data
    tel_q = db.query(Telemetry)
    if battery:
        tel_q = tel_q.filter(Telemetry.battery_id == battery.id)
    if data_source and data_source != "all":
        tel_q = tel_q.filter(Telemetry.data_source == data_source)
    if start_date:
        tel_q = tel_q.filter(Telemetry.timestamp >= start_date)
    if end_date:
        tel_q = tel_q.filter(Telemetry.timestamp <= end_date)
    telemetry_rows = tel_q.order_by(Telemetry.timestamp.desc()).limit(250).all()

    metrics_row = None
    if battery:
        metrics_row = (
            db.query(BatteryMetric)
            .filter(BatteryMetric.battery_id == battery.id)
            .order_by(BatteryMetric.timestamp.desc())
            .first()
        )

    lifecycle_rows = (
        db.query(LifecycleEvent)
        .filter(LifecycleEvent.battery_id == battery.id)
        .order_by(LifecycleEvent.event_timestamp.desc())
        .limit(50)
        .all()
        if battery
        else []
    )
    maint_rows = (
        db.query(MaintenanceRecord)
        .filter(MaintenanceRecord.battery_id == battery.id)
        .order_by(MaintenanceRecord.inspection_date.desc())
        .limit(30)
        .all()
        if battery
        else []
    )
    pred_rows = (
        db.query(MLPrediction)
        .filter(MLPrediction.battery_id == battery.id)
        .order_by(MLPrediction.prediction_timestamp.desc())
        .limit(30)
        .all()
        if battery
        else []
    )
    sl_rows = (
        db.query(SecondLifeAssessment)
        .filter(SecondLifeAssessment.battery_id == battery.id)
        .order_by(SecondLifeAssessment.assessment_date.desc())
        .limit(20)
        .all()
        if battery
        else []
    )
    rec_rows = (
        db.query(RecyclingRecord)
        .filter(RecyclingRecord.battery_id == battery.id)
        .order_by(RecyclingRecord.recycling_date.desc())
        .limit(20)
        .all()
        if battery
        else []
    )

    if file_format == "csv":
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["BatteryChain AI Report", REPORT_TITLES.get(report_type, report_type)])
            writer.writerow(["Generated UTC", datetime.now(timezone.utc).isoformat()])
            writer.writerow(["Battery Code", battery.battery_code if battery else "ALL"])
            writer.writerow(["Data Source Filter", data_source])
            writer.writerow([])

            if report_type in ("lifecycle_history", "digital_battery_passport"):
                writer.writerow(["Timestamp", "Event Type", "Previous Stage", "New Stage", "Record Hash", "Integrity Status"])
                for ev in lifecycle_rows:
                    writer.writerow([ev.event_timestamp.isoformat(), ev.event_type, ev.previous_stage, ev.new_stage, ev.record_hash, ev.integrity_status])
            elif report_type in ("maintenance_inspection",):
                writer.writerow(["Inspection Date", "Issue", "Measured Cap (Ah)", "Measured SOH (%)", "Action", "Recommendation"])
                for m in maint_rows:
                    writer.writerow([m.inspection_date.isoformat(), m.issue_description, m.measured_capacity_ah, m.measured_soh, m.action_taken, m.recommendation])
            elif report_type in ("ai_prediction",):
                writer.writerow(["Timestamp", "Prediction Type", "Value", "Anomaly Score", "Applicability", "Source"])
                for p in pred_rows:
                    writer.writerow([p.prediction_timestamp.isoformat(), p.prediction_type, p.prediction_value, p.anomaly_score, p.applicability_status, p.data_source])
            else:
                writer.writerow(["Timestamp", "Voltage (V)", "Current (A)", "Power (W)", "Battery Temp (C)", "Ambient Temp (C)", "SOC (%)", "Motor Status", "Source"])
                for t in telemetry_rows:
                    writer.writerow([t.timestamp.isoformat(), t.voltage_v, t.current_a, t.power_w, t.battery_temperature_c, t.ambient_temperature_c, t.soc_percent, t.motor_status, t.data_source])
    else:
        doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.8 * cm, bottomMargin=2.0 * cm)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("BCTitle", parent=styles["Heading1"], fontSize=16, textColor=colors.HexColor("#0F172A"), spaceAfter=4)
        sub_style = ParagraphStyle("BCSub", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=10)
        h2_style = ParagraphStyle("BCH2", parent=styles["Heading2"], fontSize=11, textColor=colors.HexColor("#166534"), spaceBefore=10, spaceAfter=4)

        elements: List[Any] = []
        elements.append(Paragraph("BatteryChain AI — Intelligent Battery Lifecycle Management", sub_style))
        elements.append(Paragraph(REPORT_TITLES.get(report_type, report_type), title_style))

        date_range_label = f"{start_date.isoformat() if start_date else 'Inception'} to {end_date.isoformat() if end_date else 'Latest'}"
        elements.append(
            Paragraph(
                f"<b>Battery:</b> {battery.battery_code if battery else 'All'} | "
                f"<b>Generated (UTC):</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')} | "
                f"<b>Source:</b> {data_source} | <b>Range:</b> {date_range_label}",
                sub_style,
            )
        )

        if battery:
            summary_data = [
                ["Battery Code", battery.battery_code, "Serial Number", battery.serial_number],
                ["Chemistry", battery.chemistry, "Configuration", f"{battery.nominal_voltage}V / {battery.rated_capacity_ah}Ah ({battery.series_cell_count}S)"],
                ["Lifecycle Stage", battery.lifecycle_stage, "Status", battery.operational_status],
                [
                    "Energy Consumed / Charged",
                    f"{metrics_row.energy_consumed_wh:.3f} Wh / {metrics_row.energy_charged_wh:.3f} Wh" if metrics_row else "N/A",
                    "Equivalent Full Cycles",
                    f"{metrics_row.equivalent_full_cycles:.3f}" if metrics_row else "0.000",
                ],
                [
                    "Estimated SOC / Measured SOH",
                    f"{metrics_row.estimated_soc if metrics_row and metrics_row.estimated_soc is not None else 'N/A'}% / {metrics_row.measured_soh if metrics_row and metrics_row.measured_soh is not None else 'N/A'}%",
                    "Integrity Status",
                    "SHA-256 Off-Chain (Blockchain not enabled)",
                ],
            ]
            t = Table(summary_data, colWidths=[3.8 * cm, 4.8 * cm, 3.8 * cm, 4.8 * cm])
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#F1F5F9")),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 8),
                        ("PADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            elements.append(t)
            elements.append(Spacer(1, 8))

        # Chart if telemetry exists
        chart_tmp = reports_dir / f"_tmp_chart_{report_id}.png"
        if telemetry_rows and _generate_telemetry_chart_png(telemetry_rows, chart_tmp):
            elements.append(Image(str(chart_tmp), width=16.5 * cm, height=6.0 * cm))
            elements.append(Spacer(1, 6))

        if battery and report_type in ("predictive_maintenance", "complete_lifecycle", "battery_health"):
            adv = compute_maintenance_advisory(db, battery)
            elements.append(Paragraph("Predictive Maintenance Advisory", h2_style))
            elements.append(Paragraph(f"<b>Status:</b> {adv['advisory_status']}", styles["Normal"]))
            for r in adv["reasons"]:
                elements.append(Paragraph(f"• {r}", styles["Normal"]))

        if telemetry_rows and report_type in ("daily_monitoring", "energy_consumption", "complete_lifecycle"):
            tel_summary = summarize_telemetry_window(telemetry_rows, battery) if battery else {}
            elements.append(Paragraph("Recent Telemetry Snapshot (Latest 10 Samples)", h2_style))
            rows = [["Timestamp (UTC)", "V (V)", "I (A)", "P (W)", "Temp (C)", "SOC (%)", "Source"]]
            for p in telemetry_rows[:10]:
                rows.append([
                    p.timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    f"{p.voltage_v:.2f}" if p.voltage_v is not None else "N/A",
                    f"{p.current_a:.2f}" if p.current_a is not None else "N/A",
                    f"{p.power_w:.2f}" if p.power_w is not None else "N/A",
                    f"{p.battery_temperature_c:.1f}" if p.battery_temperature_c is not None else "N/A",
                    f"{p.soc_percent:.1f}" if p.soc_percent is not None else "N/A",
                    p.data_source,
                ])
            tbl = Table(rows, repeatRows=1)
            tbl.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                        ("FONTSIZE", (0, 0), (-1, -1), 7.5),
                        ("PADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            elements.append(tbl)
            if tel_summary:
                elements.append(Spacer(1, 6))
                elements.append(
                    Paragraph(
                        f"Window Avg Voltage: {tel_summary.get('average_voltage_v')} V | "
                        f"Max Temp: {tel_summary.get('maximum_temperature_c')} C | "
                        f"Voltage Sag: {tel_summary.get('voltage_sag_v')} V",
                        sub_style,
                    )
                )

        if lifecycle_rows and report_type in ("lifecycle_history", "digital_battery_passport", "complete_lifecycle"):
            elements.append(Paragraph("Lifecycle & Integrity History", h2_style))
            rows = [["Timestamp (UTC)", "Event", "Transition", "SHA-256 Prefix"]]
            for ev in lifecycle_rows[:12]:
                rows.append([
                    ev.event_timestamp.strftime("%Y-%m-%d %H:%M:%S"),
                    ev.event_type,
                    f"{ev.previous_stage or '-'} -> {ev.new_stage or '-'}",
                    ev.record_hash[:18] + "...",
                ])
            tbl = Table(rows, repeatRows=1)
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("FONTSIZE", (0, 0), (-1, -1), 7.5)]))
            elements.append(tbl)

        if pred_rows and report_type in ("ai_prediction", "complete_lifecycle", "battery_health"):
            elements.append(Paragraph("AI / ML Predictions & Model Metadata", h2_style))
            manifest = model_registry.load_manifest() or {}
            elements.append(Paragraph(f"Model Dataset: {manifest.get('dataset_name', 'N/A')} | Training TS: {manifest.get('training_timestamp', 'N/A')}", sub_style))
            rows = [["Timestamp", "Type", "Value", "Anomaly Score", "Applicability"]]
            for p in pred_rows[:10]:
                rows.append([
                    p.prediction_timestamp.strftime("%Y-%m-%d %H:%M"),
                    p.prediction_type,
                    str(p.prediction_value) if p.prediction_value is not None else "N/A",
                    str(p.anomaly_score) if p.anomaly_score is not None else "-",
                    p.applicability_status,
                ])
            tbl = Table(rows, repeatRows=1)
            tbl.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")), ("FONTSIZE", (0, 0), (-1, -1), 7.5)]))
            elements.append(tbl)

        if sl_rows and report_type in ("second_life_assessment", "complete_lifecycle"):
            elements.append(Paragraph("Second-Life Assessments (Advisory)", h2_style))
            for sl in sl_rows[:5]:
                elements.append(Paragraph(f"• {sl.assessment_date.strftime('%Y-%m-%d')}: {sl.recommended_application} ({sl.assessment_status}) — {sl.inspection_result}", styles["Normal"]))

        if rec_rows and report_type in ("recycling", "complete_lifecycle"):
            elements.append(Paragraph("Recycling Records", h2_style))
            for rc in rec_rows[:5]:
                elements.append(Paragraph(f"• {rc.recycling_date.strftime('%Y-%m-%d')}: Status={rc.processing_status} | Hash={rc.record_hash[:16]}...", styles["Normal"]))

        elements.append(Spacer(1, 12))
        elements.append(
            Paragraph(
                "<b>Assessment Limitations & Provenance Notice:</b> BatteryChain AI is an academic monitoring prototype. "
                "Simulated data is tagged separately from physical hardware telemetry. ML predictions trained on 1S NASA lab cells "
                "are marked experimental when applied to a 2S 7.4V pack. Blockchain verification is not enabled in this phase.",
                sub_style,
            )
        )

        doc.build(elements, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
        if chart_tmp.exists():
            chart_tmp.unlink(missing_ok=True)

    rep = Report(
        id=report_id,
        battery_id=battery.id if battery else None,
        report_type=report_type,
        file_format=ext,
        generated_by=generated_by_id,
        file_path=str(out_path),
        report_status="completed",
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return rep
