"""
邀请日汇总指标输出。
"""

import json
import math
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


class InviteDailyMetricsReporter:
    """从 t_invite_record 生成日汇总指标并落盘。"""

    def __init__(self, db_manager, log_dir: str = "logs"):
        self.db = db_manager
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(exist_ok=True)

    @staticmethod
    def _percentile(values: List[float], q: float) -> float:
        if not values:
            return 0.0
        sorted_values = sorted(values)
        if len(sorted_values) == 1:
            return float(sorted_values[0])
        idx = q * (len(sorted_values) - 1)
        lo = math.floor(idx)
        hi = math.ceil(idx)
        if lo == hi:
            return float(sorted_values[lo])
        weight = idx - lo
        return float(sorted_values[lo] * (1 - weight) + sorted_values[hi] * weight)

    def build_report(self, day: Optional[str] = None) -> Dict[str, Any]:
        """生成指定日期（YYYY-MM-DD）的指标，默认当天。"""
        report_day = day or datetime.now().strftime("%Y-%m-%d")
        sql_total = """
            SELECT
                COUNT(*) AS total_count,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_count
            FROM t_invite_record
            WHERE DATE(invite_time) = %s
        """
        sql_status = """
            SELECT status, COUNT(*) AS cnt
            FROM t_invite_record
            WHERE DATE(invite_time) = %s
            GROUP BY status
            ORDER BY cnt DESC
        """
        sql_latency = """
            SELECT TIMESTAMPDIFF(SECOND, invite_time, created_at) AS latency_seconds
            FROM t_invite_record
            WHERE DATE(invite_time) = %s
              AND invite_time IS NOT NULL
              AND created_at IS NOT NULL
        """

        total_rows = self.db.execute_query(sql_total, (report_day,)) or []
        status_rows = self.db.execute_query(sql_status, (report_day,)) or []
        latency_rows = self.db.execute_query(sql_latency, (report_day,)) or []

        total_count = int((total_rows[0].get("total_count") or 0) if total_rows else 0)
        success_count = int((total_rows[0].get("success_count") or 0) if total_rows else 0)
        failed_count = max(total_count - success_count, 0)
        success_rate = round((success_count / total_count * 100.0), 2) if total_count else 0.0

        failure_breakdown: Dict[str, int] = {}
        for row in status_rows:
            status = str(row.get("status") or "unknown")
            if status == "success":
                continue
            failure_breakdown[status] = int(row.get("cnt") or 0)

        latencies: List[float] = []
        for row in latency_rows:
            sec = row.get("latency_seconds")
            if sec is None:
                continue
            latencies.append(float(sec) * 1000.0)

        avg_latency_ms = round(sum(latencies) / len(latencies), 2) if latencies else 0.0
        p95_latency_ms = round(self._percentile(latencies, 0.95), 2) if latencies else 0.0

        return {
            "date": report_day,
            "total_count": total_count,
            "success_count": success_count,
            "failed_count": failed_count,
            "success_rate": success_rate,
            "failure_breakdown": failure_breakdown,
            "latency": {
                "sample_count": len(latencies),
                "avg_ms": avg_latency_ms,
                "p95_ms": p95_latency_ms,
            },
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }

    def save_report(self, report: Dict[str, Any]) -> Path:
        out = self.log_dir / f"invite_daily_summary_{report['date'].replace('-', '')}.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        return out
