"""
数据库管理模块 - 管理MySQL数据库连接和操作
"""

import json
import logging
from typing import List, Dict, Optional, Any

import pymysql

from env_config import env_config

logger = logging.getLogger(__name__)


class DatabaseManager:
    """MySQL数据库管理器"""

    def __init__(self):
        self.connection = None
        self._init_connection()

    def _init_connection(self):
        """初始化数据库连接"""
        try:
            host = getattr(env_config, "db_host", "localhost")
            port = int(getattr(env_config, "db_port", 3306))
            user = getattr(env_config, "db_user", "root")
            password = getattr(env_config, "db_password", "")
            database = getattr(env_config, "db_name", "telegram_auto")

            logger.info(
                "数据库配置: host=%s, port=%s, user=%s, password=%s, database=%s",
                host,
                port,
                user,
                password,
                database,
            )

            self.connection = pymysql.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                charset="utf8mb4",
                cursorclass=pymysql.cursors.DictCursor,
                autocommit=False,
            )
            logger.info("MySQL数据库连接成功")

        except Exception as e:
            logger.error("MySQL数据库连接失败: %s", e)
            self.connection = None

    def get_connection(self):
        """获取数据库连接"""
        try:
            if self.connection is None or not self.connection.open:
                self._init_connection()
            return self.connection
        except Exception as e:
            logger.error("获取数据库连接失败: %s", e)
            self.connection = None
            return None

    def ping(self) -> bool:
        """检测数据库连接是否可用"""
        try:
            conn = self.get_connection()
            if conn is None:
                return False
            conn.ping(reconnect=True)
            return True
        except Exception as e:
            logger.error("数据库连接检测失败: %s", e)
            return False

    def execute_query(self, sql: str, params: tuple = None) -> List[Dict]:
        """执行查询语句，返回多条记录"""
        try:
            conn = self.get_connection()
            if conn is None:
                return []

            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                result = cursor.fetchall()
                return result if result else []

        except Exception as e:
            logger.error("执行查询失败: %s, sql=%s, params=%s", e, sql, params)
            return []

    def fetch_one(self, sql: str, params: tuple = None) -> Optional[Dict]:
        """查询单条记录"""
        result = self.execute_query(sql, params)
        return result[0] if result else None

    def fetch_all(self, sql: str, params: tuple = None) -> List[Dict]:
        """查询多条记录（execute_query别名）"""
        return self.execute_query(sql, params)

    def execute_update(self, sql: str, params: tuple = None) -> int:
        """执行更新语句，返回影响的行数"""
        conn = None
        try:
            conn = self.get_connection()
            if conn is None:
                return 0

            with conn.cursor() as cursor:
                affected_rows = cursor.execute(sql, params or ())
                conn.commit()
                return affected_rows

        except Exception as e:
            logger.error("执行更新失败: %s, sql=%s, params=%s", e, sql, params)
            if conn:
                conn.rollback()
            return 0

    def execute_many(self, sql: str, params_list: List[tuple]) -> int:
        """批量执行SQL，返回影响的总行数"""
        conn = None
        try:
            conn = self.get_connection()
            if conn is None:
                return 0

            with conn.cursor() as cursor:
                affected_rows = cursor.executemany(sql, params_list)
                conn.commit()
                return affected_rows

        except Exception as e:
            logger.error("批量执行SQL失败: %s, sql=%s", e, sql)
            if conn:
                conn.rollback()
            return 0

    def insert(self, sql: str, params: tuple = None) -> int:
        """执行插入语句并返回自增ID"""
        conn = None
        try:
            conn = self.get_connection()
            if conn is None:
                return 0

            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                last_id = cursor.lastrowid
                conn.commit()
                return int(last_id) if last_id else 0

        except Exception as e:
            logger.error("执行插入失败: %s, sql=%s, params=%s", e, sql, params)
            if conn:
                conn.rollback()
            return 0

    def execute_transaction(self, sql_list: List[tuple]) -> bool:
        """
        执行事务
        sql_list 格式:
        [
            ("UPDATE ...", (param1, param2)),
            ("INSERT ...", (param1,))
        ]
        """
        conn = None
        try:
            conn = self.get_connection()
            if conn is None:
                return False

            with conn.cursor() as cursor:
                for sql, params in sql_list:
                    cursor.execute(sql, params or ())
                conn.commit()
                return True

        except Exception as e:
            logger.error("执行事务失败: %s", e)
            if conn:
                conn.rollback()
            return False

    @staticmethod
    def to_json(data: Any) -> str:
        """Python对象转JSON字符串"""
        try:
            return json.dumps(data, ensure_ascii=False)
        except Exception as e:
            logger.error("对象转JSON失败: %s", e)
            return "{}"

    @staticmethod
    def from_json(raw: Any) -> Any:
        """JSON字符串转Python对象"""
        if raw is None or raw == "":
            return {}

        if isinstance(raw, (dict, list)):
            return raw

        try:
            return json.loads(raw)
        except Exception as e:
            logger.error("JSON解析失败: %s, raw=%s", e, raw)
            return {}

    def table_exists(self, table_name: str) -> bool:
        """检查表是否存在"""
        sql = """
        SELECT COUNT(*) AS cnt
        FROM information_schema.tables
        WHERE table_schema = %s AND table_name = %s
        """
        database = getattr(env_config, "db_name", "telegram_auto")
        row = self.fetch_one(sql, (database, table_name))
        return bool(row and row.get("cnt", 0) > 0)

    def close(self):
        """关闭数据库连接"""
        try:
            if self.connection and self.connection.open:
                self.connection.close()
                logger.info("MySQL数据库连接已关闭")
        except Exception as e:
            logger.error("关闭数据库连接失败: %s", e)


# 全局数据库管理器实例
database_manager = DatabaseManager()
