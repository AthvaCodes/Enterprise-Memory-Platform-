"""Remove derived search/report history when an underlying source is deleted or redacted."""

import json

from sqlalchemy.orm import Session

from app.models.db_models import QueryHistory, Report, ReportSource
from app.services.rag_service import get_rag_service


def purge_derived_source_data(db: Session, source_type: str, source_id: int) -> dict[str, int]:
    source_id_text = str(source_id)
    histories = db.query(QueryHistory).filter(QueryHistory.citations_json.contains(source_id_text)).all()
    removed_histories = 0
    for history in histories:
        try:
            citations = json.loads(history.citations_json or "[]")
        except (TypeError, ValueError):
            continue
        if any(str(item.get("source_id")) == source_id_text and item.get("source_type") == source_type for item in citations if isinstance(item, dict)):
            db.delete(history)
            removed_histories += 1

    report_source_rows = db.query(ReportSource).filter_by(source_type=source_type, source_id=source_id).all()
    report_ids = {item.report_id for item in report_source_rows}
    for item in report_source_rows:
        db.delete(item)

    deleted_reports = 0
    if source_type == "meeting" and report_ids:
        reports = db.query(Report).filter(Report.id.in_(report_ids)).all()
        rag = get_rag_service()
        for report in reports:
            rag.delete_source(source_type="report", source_id=str(report.id))
            db.delete(report)
            deleted_reports += 1
        db.query(ReportSource).filter(ReportSource.report_id.in_(report_ids)).delete(synchronize_session=False)

    return {"query_history_removed": removed_histories, "reports_removed": deleted_reports}
