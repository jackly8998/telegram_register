"""
数据库管理模块 - 管理MySQL数据库连接和操作
"""

import pymysql
import logging
from typing import List, Dict, Optional, Any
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
            # 从环境变量获取数据库配置
            host = getattr(env_config, 'db_host', 'localhost')
            port = int(getattr(env_config, 'db_port', 3306))
            user = getattr(env_config, 'db_user', 'root')
            password = getattr(env_config, 'db_password', '')
            database = getattr(env_config, 'db_name', 'telegram_auto')
            logger.info(f"数据库配置: host={host}, port={port}, user={user}, password={password}, database={database}")
            self.connection = pymysql.connect(
                host=host,
                port=port,
                user=user,
                password=password,
                database=database,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            logger.info("MySQL数据库连接成功")
            
        except Exception as e:
            logger.error(f"MySQL数据库连接失败: {e}")
            self.connection = None
    
    def get_connection(self):
        """获取数据库连接"""
        if self.connection is None or not self.connection.open:
            self._init_connection()
        return self.connection
    
    def execute_query(self, sql: str, params: tuple = None) -> List[Dict]:
        """执行查询语句"""
        try:
            conn = self.get_connection()
            if conn is None:
                return []
            
            with conn.cursor() as cursor:
                cursor.execute(sql, params or ())
                result = cursor.fetchall()
                return result
                
        except Exception as e:
            logger.error(f"执行查询失败: {e}")
            return []
    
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
            logger.error(f"执行更新失败: {e}")
            if conn:
                conn.rollback()
            return 0
    
    def close(self):
        """关闭数据库连接"""
        if self.connection and self.connection.open:
            self.connection.close()
            logger.info("MySQL数据库连接已关闭")

# 全局数据库管理器实例
database_manager = DatabaseManager()
