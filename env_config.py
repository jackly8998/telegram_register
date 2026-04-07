"""
环境变量配置加载器 - 从.env文件和环境变量加载系统配置
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from config_manager import get_env_resolver

# 加载.env文件
load_dotenv()

class EnvConfig:
    """环境配置管理类"""

    def __init__(self):
        self._env = get_env_resolver()

    def _get(self, *keys: str, default=None):
        return self._env.get(*keys, default=default)
    
    @staticmethod
    def _to_bool(value: str, default: bool = False) -> bool:
        """将环境变量字符串转换为布尔值"""
        if value is None:
            return default
        return str(value).strip().lower() in ("1", "true", "yes", "on")

    @staticmethod
    def _validate_int_env(
        errors: list,
        key: str,
        *,
        required: bool = False,
        minimum: int = None
    ) -> None:
        """校验整数环境变量（用于启动期前置失败）"""
        raw = os.getenv(key)
        if raw is None or str(raw).strip() == "":
            if required:
                errors.append(f"{key} 未设置")
            return
        try:
            value = int(raw)
            if minimum is not None and value < minimum:
                errors.append(f"{key} 必须 >= {minimum}，当前为 {value}")
        except ValueError:
            errors.append(f"{key} 必须是整数，当前值: {raw}")

    @staticmethod
    def _validate_bool_env(errors: list, key: str) -> None:
        """校验布尔环境变量"""
        raw = os.getenv(key)
        if raw is None or str(raw).strip() == "":
            return
        if str(raw).strip().lower() not in ("1", "0", "true", "false", "yes", "no", "on", "off"):
            errors.append(f"{key} 必须是布尔值（true/false/1/0/yes/no/on/off），当前值: {raw}")
    
    @property
    def api_id(self):
        """获取API ID"""
        return self._get('API_ID', 'TELEGRAM_API_ID')
    
    @property
    def api_hash(self):
        """获取API Hash"""
        return self._get('API_HASH', 'TELEGRAM_API_HASH')
    
    @property
    def phone_number(self):
        """获取手机号"""
        return os.getenv('PHONE_NUMBER')
    
    @property
    def session_name(self):
        """获取会话名称"""
        return os.getenv('SESSION_NAME', 'my_session')
    
    @property
    def bot_token(self):
        """获取机器人Token"""
        return os.getenv('BOT_TOKEN')
    
    @property
    def admin_user_id(self):
        """获取管理员用户ID"""
        return os.getenv('ADMIN_USER_ID')
    
    @property
    def log_level(self):
        """获取日志级别"""
        return self._get('LOG_LEVEL', default='INFO')
    
    @property
    def max_concurrent_sessions(self):
        """获取最大并发会话数"""
        return int(os.getenv('MAX_CONCURRENT_SESSIONS', '5'))
    
    @property
    def session_timeout(self):
        """获取会话超时时间（秒）"""
        return int(os.getenv('SESSION_TIMEOUT', '300'))
    
    @property
    def retry_attempts(self):
        """获取重试次数"""
        return int(self._get('RETRY_ATTEMPTS', 'CONNECTION_RETRIES', default='3'))
    
    @property
    def retry_delay(self):
        """获取重试延迟（秒）"""
        return int(self._get('RETRY_DELAY', 'RECONNECT_DELAY', default='5'))
    
    @property
    def enable_logging(self):
        """是否启用日志"""
        return os.getenv('ENABLE_LOGGING', 'true').lower() == 'true'
    
    @property
    def log_file(self):
        """获取日志文件路径"""
        return os.getenv('LOG_FILE', 'telegram_multi_session.log')
    
    @property
    def backup_sessions(self):
        """是否备份会话"""
        return os.getenv('BACKUP_SESSIONS', 'true').lower() == 'true'
    
    @property
    def backup_interval(self):
        """获取备份间隔（小时）"""
        return int(os.getenv('BACKUP_INTERVAL', '24'))
    
    @property
    def auto_reconnect(self):
        """是否自动重连"""
        return os.getenv('AUTO_RECONNECT', 'true').lower() == 'true'
    
    @property
    def connection_timeout(self):
        """获取连接超时时间（秒）"""
        return int(os.getenv('CONNECTION_TIMEOUT', '30'))
    
    @property
    def request_timeout(self):
        """获取请求超时时间（秒）"""
        return int(os.getenv('REQUEST_TIMEOUT', '60'))
    
    @property
    def flood_wait_delay(self):
        """获取FloodWait延迟（秒）"""
        return int(os.getenv('FLOOD_WAIT_DELAY', '60'))
    
    @property
    def max_messages_per_minute(self):
        """获取每分钟最大消息数"""
        return int(os.getenv('MAX_MESSAGES_PER_MINUTE', '20'))
    
    @property
    def enable_rate_limiting(self):
        """是否启用速率限制"""
        return os.getenv('ENABLE_RATE_LIMITING', 'true').lower() == 'true'
    
    @property
    def session_directory(self):
        """获取会话目录"""
        return self._get('SESSION_DIRECTORY', 'SESSIONS_DIR', default='sessions')
    
    @property
    def backup_directory(self):
        """获取备份目录"""
        return os.getenv('BACKUP_DIRECTORY', 'session_backup')
    
    @property
    def enable_encryption(self):
        """是否启用加密"""
        return os.getenv('ENABLE_ENCRYPTION', 'false').lower() == 'true'
    
    @property
    def encryption_key(self):
        """获取加密密钥"""
        return os.getenv('ENCRYPTION_KEY')
    
    @property
    def enable_compression(self):
        """是否启用压缩"""
        return os.getenv('ENABLE_COMPRESSION', 'false').lower() == 'true'
    
    @property
    def enable_proxy(self):
        """是否启用代理模式"""
        return os.getenv('ENABLE_PROXY', 'false').lower() == 'true'
    
    @property
    def proxy_pool_file(self):
        """获取代理池文件路径"""
        return os.getenv('PROXY_POOL_FILE', 'proxies.txt')
    
    @property
    def proxy_host(self):
        """获取代理主机"""
        return os.getenv('PROXY_HOST')
    
    @property
    def proxy_port(self):
        """获取代理端口"""
        return os.getenv('PROXY_PORT')
    
    @property
    def proxy_username(self):
        """获取代理用户名"""
        return os.getenv('PROXY_USERNAME')
    
    @property
    def proxy_password(self):
        """获取代理密码"""
        return os.getenv('PROXY_PASSWORD')
    
    @property
    def proxy_type(self):
        """获取代理类型"""
        return os.getenv('PROXY_TYPE', 'socks5')
    
    @property
    def db_host(self):
        """获取数据库主机"""
        return os.getenv('DB_HOST', 'localhost')
    
    @property
    def db_port(self):
        """获取数据库端口"""
        return int(os.getenv('DB_PORT', '3306'))
    
    @property
    def db_user(self):
        """获取数据库用户名"""
        return os.getenv('DB_USER', 'root')
    
    @property
    def db_password(self):
        """获取数据库密码"""
        return os.getenv('DB_PASSWORD', '')
    
    @property
    def db_name(self):
        """获取数据库名称"""
        return os.getenv('DB_NAME', 'telegram_auto')
    
    @property
    def invite_enabled(self):
        """人工总开关：是否允许执行邀请任务"""
        return self._to_bool(self._get('INVITE_ENABLED'), True)
    
    @property
    def invite_circuit_max_consecutive_failures(self):
        """熔断阈值：连续失败次数"""
        return int(self._get('INVITE_CIRCUIT_MAX_CONSECUTIVE_FAILURES', default='5'))
    
    @property
    def invite_circuit_max_peer_flood_hits(self):
        """熔断阈值：PeerFlood 命中次数"""
        return int(self._get('INVITE_CIRCUIT_MAX_PEER_FLOOD_HITS', default='1'))

    @property
    def usernames_file(self):
        """邀请用户名文件路径"""
        return self._get('USERNAMES_FILE', default='usernames.txt')

    @property
    def invite_config_file(self):
        """邀请配置文件路径"""
        return self._get('INVITE_CONFIG_FILE', default='config.json')
    
    def get_telethon_proxy(self):
        """获取Telethon代理配置（单个代理）"""
        if not self.enable_proxy or not self.proxy_host or not self.proxy_port:
            return None
        
        proxy_config = {
            'proxy_type': self.proxy_type,
            'addr': self.proxy_host,
            'port': int(self.proxy_port),
            'rdns': True
        }
        
        if self.proxy_username and self.proxy_password:
            proxy_config['username'] = self.proxy_username
            proxy_config['password'] = self.proxy_password
        
        return proxy_config
    
    def validate_config(self):
        """验证配置"""
        errors = []
        
        if not self.api_id:
            errors.append("API_ID 未设置")
        else:
            self._validate_int_env(errors, "API_ID", required=True, minimum=1)
        
        if not self.api_hash:
            errors.append("API_HASH 未设置")

        # 关键数值项 schema 校验（缺失/类型/范围）
        self._validate_int_env(errors, "MAX_CONCURRENT_SESSIONS", minimum=1)
        self._validate_int_env(errors, "SESSION_TIMEOUT", minimum=1)
        self._validate_int_env(errors, "RETRY_ATTEMPTS", minimum=0)
        self._validate_int_env(errors, "RETRY_DELAY", minimum=0)
        self._validate_int_env(errors, "BACKUP_INTERVAL", minimum=1)
        self._validate_int_env(errors, "CONNECTION_TIMEOUT", minimum=1)
        self._validate_int_env(errors, "REQUEST_TIMEOUT", minimum=1)
        self._validate_int_env(errors, "FLOOD_WAIT_DELAY", minimum=0)
        self._validate_int_env(errors, "MAX_MESSAGES_PER_MINUTE", minimum=1)
        self._validate_int_env(errors, "PROXY_PORT", minimum=1)
        self._validate_int_env(errors, "DB_PORT", minimum=1)
        self._validate_int_env(errors, "INVITE_CIRCUIT_MAX_CONSECUTIVE_FAILURES", minimum=1)
        self._validate_int_env(errors, "INVITE_CIRCUIT_MAX_PEER_FLOOD_HITS", minimum=1)

        # 布尔项 schema 校验
        bool_keys = [
            "ENABLE_LOGGING",
            "BACKUP_SESSIONS",
            "AUTO_RECONNECT",
            "ENABLE_RATE_LIMITING",
            "ENABLE_ENCRYPTION",
            "ENABLE_COMPRESSION",
            "ENABLE_PROXY",
            "INVITE_ENABLED",
        ]
        for key in bool_keys:
            self._validate_bool_env(errors, key)

        return errors

    def print_config(self):
        """打印关键配置（脱敏）"""
        print("\n📋 环境配置:")
        print(f"API_ID: {'已设置' if self.api_id else '未设置'}")
        print(f"API_HASH: {'已设置' if self.api_hash else '未设置'}")
        print(f"SESSION_DIRECTORY: {self.session_directory}")
        print(f"LOG_LEVEL: {self.log_level}")
        print(f"INVITE_ENABLED: {self.invite_enabled}")

# 创建全局配置实例
env_config = EnvConfig()
